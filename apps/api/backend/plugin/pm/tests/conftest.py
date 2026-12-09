"""pm 单据编号（M1）测试的公共夹具。

⚠️ **这些用例断言在 service 层，不经 HTTP。** 两个理由：

- M1 没有接口（编号器由 M3 的 `pm_si` / M5 的 `pm_quote` 在事务里调），套一层 HTTP
  只是多一个壳，压不到真正的风险点
- 真正的风险点是 DB 路径：`SELECT … FOR UPDATE` 的行锁 + 「行不存在时靠唯一索引兜
  并发插入」。这条路径在 service 层才看得见，HTTP 层只能看到它冒出来的 500

本仓**没有 pytest-asyncio**（`pyproject.toml` 的 dev 组只有 pytest / pytest-sugar /
moto），所以异步夹具体一律「自己建 engine + `asyncio.run`」，同
`plugin/sms/tests/conftest.py: run_sync()` 的做法 —— 不能复用绑在 TestClient 事件循环
上的那个会话。

数据库是 `fba_test`（`get_database_url(unittest=True)`），不是开发库。
"""

from __future__ import annotations

import asyncio

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from sqlalchemy import delete, select

from backend.common.enums import PrimaryKeyType
from backend.core.conf import settings
from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.pm.model import PmDocSeq
from backend.utils.sql_parser import parse_sql_script

if TYPE_CHECKING:
    from collections.abc import Iterator

SQL_DIR = Path(__file__).resolve().parents[1] / 'sql'

#: 项目代号，写死在编号格式里（`BKK03-<DC>-DRT-<KIND>-<NNN>`）
PROJECT = 'BKK03'

#: 种子里有历史号的那几个 DC —— 夹具按它清理、重灌
SEEDED_DCS = ('DC1', 'DC2', 'DC3', 'DC4', 'DC5')

#: 并发 / 隔离用例专用的假 DC：和种子的 DC1–DC5 错开，用例之间互不干扰
TEST_DC = 'DCT'


def run_sync(coro: Any) -> Any:
    """在独立引擎 / 独立事件循环里跑一段异步代码"""
    return asyncio.run(coro)


def _seed_sql_path() -> Path:
    """当前方言 + 当前主键模式下 `fba init` 实际会执行的那份种子 SQL"""
    kind = 'init_snowflake.sql' if PrimaryKeyType(settings.DATABASE_PK_MODE) == PrimaryKeyType.snowflake else 'init.sql'
    return SQL_DIR / settings.DATABASE_TYPE / kind


async def _purge_rows(*, dc: tuple[str, ...]) -> None:
    engine = create_database_async_engine(get_database_url(unittest=True))
    try:
        async with create_database_async_session(engine).begin() as db:
            await db.execute(delete(PmDocSeq).where(PmDocSeq.dc.in_(dc)))
    finally:
        await engine.dispose()


async def _install_seed() -> None:
    """把插件的种子 SQL 原样灌进测试库

    刻意**执行真文件**而不是在 Python 里重写一份同样的行：重写就是第二份真相源，
    种子里某个 next_val 改了、这里没跟，测试还是绿的。`fba init` 走的也是
    `parse_sql_script` + `exec_driver_sql` 这条路径（`cli.py: execute_sql_scripts`）。
    """
    engine = create_database_async_engine(get_database_url(unittest=True))
    maker = create_database_async_session(engine)
    try:
        # init_snowflake 那一份写死了 ID（序列行 + 菜单行都是），重跑前先清掉否则主键冲突
        async with maker.begin() as db:
            await db.execute(delete(PmDocSeq).where(PmDocSeq.dc.in_(SEEDED_DCS)))
            conn = await db.connection()
            # 菜单同样写死了 ID（7xx 段 + M3 的 004xx）；先删本插件的全部菜单，不碰 WIR 的「项目管理」
            pm_menu_names = (
                "'PluginPmDocSeq', 'QueryPmDocSeq', "
                "'PluginPmSi', 'QueryPmSi', 'AddPmSi', 'EditPmSi', 'DeletePmSi', 'SendPmSi', "
                "'PluginPmParty', 'QueryPmParty', 'AddPmParty', 'EditPmParty', 'DeletePmParty', "
                "'PluginPmMail', 'QueryPmMail', 'TestPmMail', "
                "'PluginPmQuote', 'QueryPmQuote', 'AddPmQuote', 'EditPmQuote', 'DeletePmQuote', 'ExportPmQuote', "
                "'PluginPmQuoteOut', 'PluginPmWork', 'QueryPmWork', 'AddPmWork', 'EditPmWork', 'DeletePmWork'"
            )
            await conn.exec_driver_sql(f'delete from sys_menu where name in ({pm_menu_names})')
        statements = await parse_sql_script(str(_seed_sql_path()))
        async with maker.begin() as db:
            conn = await db.connection()
            for statement in statements:
                await conn.exec_driver_sql(statement)
    finally:
        await engine.dispose()


@pytest.fixture
def seq_rows() -> Iterator[None]:
    """清掉假 DC 的行 → 重灌种子 → 退出时再清假 DC 的行

    **非 autouse**：`test_pm_sql_scripts.py` 只读文件、不该连库（连了就得先建表，
    那会把「纯静态检查」变成「依赖数据库状态」）。`test_doc_seq.py` 在模块顶上用
    `pytestmark = pytest.mark.usefixtures('seq_rows')` 整体挂上。

    前后都清，是因为上一轮崩在「事务已提交、行还在」的状态会让下一轮的
    「从头开始」假设不成立（同 `plugin/sms/tests/conftest.py: purge_sms_rows`）。
    """
    run_sync(_purge_rows(dc=(TEST_DC,)))
    run_sync(_install_seed())
    yield
    run_sync(_purge_rows(dc=(TEST_DC,)))


async def read_next_val(*, dc: str, pack: str, doc_type: str) -> int | None:
    """读库里那一行的 `next_val`（没有这一行返回 None）"""
    engine = create_database_async_engine(get_database_url(unittest=True))
    try:
        async with create_database_async_session(engine)() as db:
            return await db.scalar(
                select(PmDocSeq.next_val).where(
                    PmDocSeq.project == PROJECT,
                    PmDocSeq.dc == dc,
                    PmDocSeq.pack == pack,
                    PmDocSeq.doc_type == doc_type,
                    PmDocSeq.deleted == 0,
                )
            )
    finally:
        await engine.dispose()


async def read_prefix(*, dc: str, pack: str, doc_type: str) -> str | None:
    engine = create_database_async_engine(get_database_url(unittest=True))
    try:
        async with create_database_async_session(engine)() as db:
            return await db.scalar(
                select(PmDocSeq.prefix).where(
                    PmDocSeq.project == PROJECT,
                    PmDocSeq.dc == dc,
                    PmDocSeq.pack == pack,
                    PmDocSeq.doc_type == doc_type,
                )
            )
    finally:
        await engine.dispose()
