"""单据编号服务（M1）。

编号格式（卡片口径）：

```
主楼    BKK03-<DC>-DRT-<KIND>-<NNN>
FITOUT  BKK03-<DC>-FITOUT-DRT-<KIND>-<NNN>
KIND ∈ AUT / QIN / QTN      NNN 三位补零，从 001 起
```

`DRT` 是签发方（本项目的总包），写死不进表 —— 它不是业务参数，改它等于所有历史
编号对不上。

## 并发安全（3 条，缺一条就会重号）

1. **读-改-写在一个事务里 + 行锁**：`SELECT … FOR UPDATE`（`crud_doc_seq.get_for_update`）
2. **行不存在时不靠「先查再插」**：直接 INSERT，靠 `(project, dc, pack, doc_type)` 的
   唯一索引兜并发 —— 查了再插在这中间有窗口，两个请求都会看见「不存在」
3. **撞唯一索引后重试一次**，走第 1 步那条路。⚠️ 捕获必须在 **SAVEPOINT** 里：
   PostgreSQL 上一条语句失败会把整个事务置成 aborted，裸 `try/except` 之后的每条
   语句都报 `InFailedSQLTransactionError`（`alembic/AGENTS.md` 记过同一件事，
   那边是 DDL、这边是 DML）

## 事务归属

本服务的所有方法**不提交**（同 `app/admin/service/*`）：`db` 是调用方的会话，M3 的
单据创建会和「发号 + 写单据」放在同一个事务里 —— 单据写失败时号必须跟着回滚，
否则会空号。调用方用 `CurrentSessionTransaction`（写接口）或自己 `maker.begin()`。

⚠️ 发号之后到提交之前，这一行一直被行锁占着。M3 的调用顺序要「先写单据、最后发号」
或者接受这一小段串行 —— 单行锁在 QPS 个位数下不是瓶颈，但别在锁里做 IO。
"""

from typing import Final

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.exception import errors
from backend.common.log import log
from backend.common.pagination import paging_data
from backend.plugin.pm.crud.crud_doc_seq import doc_seq_dao
from backend.plugin.pm.enums import PM_DOC_TYPE_VALUES, PM_PACK_VALUES
from backend.plugin.pm.model import PmDocSeq

#: 签发方段（Digital Revolution Technology）。写死：改它等于所有历史编号对不上
ISSUER_CODE: Final = 'DRT'

#: 序号的最短宽度。⚠️ 是**最小宽度**，不是截断 —— 到 1000 号会自然变成四位，
#: 那样远比「回绕成 001」安全（重号会让业务表唯一索引在提交时报 500）
SEQ_WIDTH: Final = 3


def build_prefix(*, project: str, dc: str, pack: str, doc_type: str) -> str:
    """拼编号前缀（不含序号）

    主楼**不带** `MAIN` 段，FITOUT **必须带** `FITOUT` 段 —— 这一条是卡片明确的格式，
    两个标段混在一份台账里时靠它区分。

    :param project: 项目代号（BKK03）
    :param dc: 数据中心代号（DC1–DC5）
    :param pack: 标段（`PmPack` 的 value）
    :param doc_type: 单据类型（`PmDocType` 的 value）
    :return: 例：`BKK03-DC1-DRT-AUT` / `BKK03-DC1-FITOUT-DRT-AUT`
    """
    if pack not in PM_PACK_VALUES:
        raise ValueError(f'未知标段 pack={pack!r}，只支持 {sorted(PM_PACK_VALUES)}')
    if doc_type not in PM_DOC_TYPE_VALUES:
        raise ValueError(f'未知单据类型 doc_type={doc_type!r}，只支持 {sorted(PM_DOC_TYPE_VALUES)}')

    segments = [project, dc]
    if pack == 'FITOUT':
        segments.append('FITOUT')
    segments.extend([ISSUER_CODE, doc_type])
    return '-'.join(segments)


def format_number(prefix: str, seq: int) -> str:
    """前缀 + 三位序号"""
    return f'{prefix}-{seq:0{SEQ_WIDTH}d}'


class DocSeqService:
    """单据编号服务类"""

    async def next_number(
        self,
        db: AsyncSession,
        *,
        project: str,
        dc: str,
        pack: str,
        doc_type: str,
    ) -> str:
        """取下一个编号（**消耗**一个号）

        :param db: 数据库会话（不提交，事务归调用方）
        :param project: 项目代号
        :param dc: 数据中心代号
        :param pack: 标段
        :param doc_type: 单据类型
        :return: 例：`BKK03-DC1-DRT-AUT-004`
        """
        prefix = build_prefix(project=project, dc=dc, pack=pack, doc_type=doc_type)
        seq = await self._take(db, project=project, dc=dc, pack=pack, doc_type=doc_type, prefix=prefix)
        return format_number(prefix, seq)

    async def peek_number(
        self,
        db: AsyncSession,
        *,
        project: str,
        dc: str,
        pack: str,
        doc_type: str,
    ) -> str:
        """预览下一个编号（**不消耗**，不加锁）

        给「新建单据」页显示「本次将使用 …」用。真正的号在 `next_number()` 那一刻才定，
        所以这和提交后拿到的号**可能不一样**（别人先发了一个）—— 界面上不要拿它当承诺。
        """
        prefix = build_prefix(project=project, dc=dc, pack=pack, doc_type=doc_type)
        row = await doc_seq_dao.get_row(db, project=project, dc=dc, pack=pack, doc_type=doc_type)
        return format_number(prefix, 1 if row is None else row.next_val)

    async def get_doc_seq_list(
        self,
        db: AsyncSession,
        *,
        dc: str | None = None,
        pack: str | None = None,
        doc_type: str | None = None,
    ) -> dict:
        """单据编号序列列表（只读，给「单据编号」页看当前计数器到哪一号）

        :param db: 数据库会话
        :param dc: 数据中心代号（不传 = 全部）
        :param pack: 标段（不传 = 全部）
        :param doc_type: 单据类型（不传 = 全部）
        :return: fastapi-pagination 的分页字典
        """
        stmt = await doc_seq_dao.get_select(dc=dc, pack=pack, doc_type=doc_type)
        return await paging_data(db, stmt)

    @staticmethod
    async def _take(
        db: AsyncSession,
        *,
        project: str,
        dc: str,
        pack: str,
        doc_type: str,
        prefix: str,
    ) -> int:
        """取一个序号并推进计数器，返回**本次发出的**号

        两条路：
        - 行已存在 → 行锁读到 `next_val`，用掉它，写回 +1
        - 行不存在 → INSERT 时直接把 `next_val` 落成 **2**（因为 001 当场发出去），
          并发里输了的那一方撞唯一索引 → 退回去走第一条路（只重试一次）
        """
        row = await doc_seq_dao.get_for_update(db, project=project, dc=dc, pack=pack, doc_type=doc_type)
        if row is not None:
            return doc_seq_dao.consume(row)

        # 🔴 建行这一步必须包在 SAVEPOINT 里：PostgreSQL 上一条语句失败会把整个事务
        # 置成 aborted，裸 try/except 之后的每条语句都报 InFailedSQLTransactionError。
        # `begin_nested()` 失败时只回滚到 SAVEPOINT，外层事务照常可用。
        pending = PmDocSeq(project=project, dc=dc, pack=pack, doc_type=doc_type, prefix=prefix, next_val=2)
        try:
            async with db.begin_nested():
                db.add(pending)
                await db.flush()
        except IntegrityError:
            # 并发里输了：另一个事务刚把这一行建出来。SAVEPOINT 回滚之后这个对象
            # 已经不在会话里了（在的话要 expunge，否则提交时又会重放一次 INSERT）
            if pending in db:
                db.expunge(pending)
            row = await doc_seq_dao.get_for_update(db, project=project, dc=dc, pack=pack, doc_type=doc_type)
            if row is None:
                # 撞了唯一索引却查不到这一行 = 数据层有别的怪事（比如被软删）。不许静默
                # 发号，宁可让这次请求失败 —— 同硬纪律 9：失败必须是可见状态
                log.error(f'PM 序列建行撞唯一索引后查不到行：{project}/{dc}/{pack}/{doc_type}')
                raise errors.ServerError from None
            return doc_seq_dao.consume(row)

        return 1


doc_seq_service: DocSeqService = DocSeqService()
