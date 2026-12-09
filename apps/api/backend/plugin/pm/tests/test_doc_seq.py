"""M1 · pm 单据编号器（`pm_doc_seq`）—— T1 / T2 / T3

编号格式（卡片口径）：

- 主楼    `BKK03-<DC>-DRT-<KIND>-<NNN>`
- FITOUT  `BKK03-<DC>-FITOUT-DRT-<KIND>-<NNN>`
- KIND ∈ AUT（授权）/ QIN（询价）/ QTN（报价），NNN 三位补零

三条用例各自要挡的东西：

| 用例 | 挡什么 | 失败形态（不测的话） |
|---|---|---|
| T1 | 12 个并发抢号互不相同且连续 | 两个请求拿到同一个号 —— 只有业务表唯一索引能兜，那时才炸 |
| T2 | MAIN / FITOUT 两条序列互不影响 | 两个标段共用一个计数器，FITOUT 的号从 008 起 |
| T3 | 历史号接续（不从 001 重发） | 装上新系统后第一批单据编号和历史单据撞号 |

⚠️ T4（号不可改：`PUT` 传 `si_no` 无效）依赖 `pm_si` 表，归 M3，不在 M1。
"""

from __future__ import annotations

import asyncio

import pytest

from sqlalchemy import select

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.pm.model import PmDocSeq
from backend.plugin.pm.service.doc_seq_service import doc_seq_service

from .conftest import PROJECT, SEEDED_DCS, TEST_DC, read_next_val, read_prefix, run_sync

#: 本模块每条用例都要「干净的种子 + 清空的假 DC」（夹具在 conftest.py）
pytestmark = pytest.mark.usefixtures('seq_rows')

#: 卡片给的历史 AUT 号最大值。`next_val` 的语义是「**下一个要发的号**」，所以种子值
#: 必须等于这里 + 1；这两个数是同一份口径的两种表达，改一个不改另一个立刻红。
HISTORICAL_AUT_MAX = {
    ('DC1', 'MAIN'): 3,
    ('DC1', 'FITOUT'): 6,
    ('DC2', 'MAIN'): 8,
    ('DC2', 'FITOUT'): 0,
    ('DC3', 'MAIN'): 2,
    ('DC3', 'FITOUT'): 1,
    ('DC4', 'MAIN'): 2,
    ('DC4', 'FITOUT'): 0,
    ('DC5', 'MAIN'): 0,
    ('DC5', 'FITOUT'): 0,
}

PACKS = ('MAIN', 'FITOUT')
KINDS = ('AUT', 'QIN', 'QTN')


def _expected(dc: str, pack: str, kind: str, seq: int) -> str:
    """按卡片口径拼出期望编号（用字符串手拼，不复用被测代码里的 build_prefix —— 复用就把 bug 一起复制了）"""
    head = f'{PROJECT}-{dc}-DRT-{kind}' if pack == 'MAIN' else f'{PROJECT}-{dc}-FITOUT-DRT-{kind}'
    return f'{head}-{seq:03d}'


async def _take_concurrently(*, dc: str, pack: str, kind: str, times: int) -> list[str]:
    """`times` 个任务各自开**独立事务**同时抢号

    各自独立事务是刻意的：行锁在提交时才释放，共用一个事务等于自己给自己排队，
    `FOR UPDATE` 那条路径根本不会被压到。
    """
    engine = create_database_async_engine(get_database_url(unittest=True))
    maker = create_database_async_session(engine)

    async def take_one() -> str:
        async with maker.begin() as db:
            return await doc_seq_service.next_number(db, project=PROJECT, dc=dc, pack=pack, doc_type=kind)

    try:
        return list(await asyncio.gather(*[take_one() for _ in range(times)]))
    finally:
        await engine.dispose()


async def _take_sequentially(*, dc: str, pack: str, kind: str, times: int) -> list[str]:
    numbers = []
    for _ in range(times):
        numbers.extend(await _take_concurrently(dc=dc, pack=pack, kind=kind, times=1))
    return numbers


async def _count_rows() -> int:
    engine = create_database_async_engine(get_database_url(unittest=True))
    try:
        async with create_database_async_session(engine)() as db:
            return len((await db.execute(select(PmDocSeq.id))).scalars().all())
    finally:
        await engine.dispose()


# ─── T1：并发抢号 ────────────────────────────────────────────────────────────────


def test_t1_twelve_concurrent_takes_are_unique_and_continuous() -> None:
    """12 个并发请求：号互不相同、连续 001–012，且一个异常都不许有

    「互不相同」是硬指标 —— 撞号在这里没被发现，就会变成两条单据同号，而业务表的
    唯一索引只会在**第二个事务提交时**才炸（`IntegrityError` → 500），那时已经无从
    知道该给谁重发。
    """
    numbers = run_sync(_take_concurrently(dc=TEST_DC, pack='MAIN', kind='AUT', times=12))

    assert len(numbers) == 12, numbers
    assert len(set(numbers)) == 12, f'出现重复编号：{sorted(numbers)}'
    assert sorted(numbers) == [_expected(TEST_DC, 'MAIN', 'AUT', seq) for seq in range(1, 13)], (
        f'号不连续或有空洞：{sorted(numbers)}'
    )
    # 计数器必须停在 13：停在 12 说明有一次「读-改-写」丢了（下次就会重发 012）
    assert run_sync(read_next_val(dc=TEST_DC, pack='MAIN', doc_type='AUT')) == 13


def test_t1_seed_row_is_created_exactly_once() -> None:
    """12 个并发里有 11 个走的是「唯一索引撞了 → 重试」这条路，表里只能有 1 行

    多出来的行意味着并发插入没被唯一索引拦住（比如少了 `(project, dc, pack, doc_type)`
    这个约束），那 T1 的「互不相同」只是这一轮运气好。
    """
    run_sync(_take_concurrently(dc=TEST_DC, pack='MAIN', kind='AUT', times=12))
    assert run_sync(_count_rows_for_test_dc()) == 1


async def _count_rows_for_test_dc() -> int:
    engine = create_database_async_engine(get_database_url(unittest=True))
    try:
        async with create_database_async_session(engine)() as db:
            return len((await db.execute(select(PmDocSeq.id).where(PmDocSeq.dc == TEST_DC))).scalars().all())
    finally:
        await engine.dispose()


# ─── T2：双序列隔离 ──────────────────────────────────────────────────────────────


def test_t2_main_and_fitout_sequences_are_independent() -> None:
    """MAIN 与 FITOUT 各从 001 起，互不影响；两边的前缀也不同

    这两条序列在库里是两行（`pack` 是唯一键的一部分），任何「按 DC + KIND 找行」的
    写法都会让它们塌成一条 —— 表现是 FITOUT 的号跟着 MAIN 走。
    """
    main_first = run_sync(_take_sequentially(dc=TEST_DC, pack='MAIN', kind='AUT', times=1))[0]
    fit_first = run_sync(_take_sequentially(dc=TEST_DC, pack='FITOUT', kind='AUT', times=1))[0]

    assert main_first == _expected(TEST_DC, 'MAIN', 'AUT', 1), main_first
    assert fit_first == _expected(TEST_DC, 'FITOUT', 'AUT', 1), fit_first
    assert main_first != fit_first

    main_second = run_sync(_take_sequentially(dc=TEST_DC, pack='MAIN', kind='AUT', times=1))[0]
    fit_second = run_sync(_take_sequentially(dc=TEST_DC, pack='FITOUT', kind='AUT', times=1))[0]

    assert main_second == _expected(TEST_DC, 'MAIN', 'AUT', 2), 'MAIN 的号被 FITOUT 抢走了'
    assert fit_second == _expected(TEST_DC, 'FITOUT', 'AUT', 2), 'FITOUT 的号被 MAIN 抢走了'
    assert run_sync(read_next_val(dc=TEST_DC, pack='MAIN', doc_type='AUT')) == 3
    assert run_sync(read_next_val(dc=TEST_DC, pack='FITOUT', doc_type='AUT')) == 3


def test_t2_prefix_column_matches_the_number_format() -> None:
    """`prefix` 列存的就是编号去掉 `-NNN` 的那一段（FITOUT 多一段，MAIN 没有）"""
    assert run_sync(read_prefix(dc='DC1', pack='MAIN', doc_type='AUT')) == f'{PROJECT}-DC1-DRT-AUT', (
        '主楼（MAIN）的编号里不该出现 MAIN 段'
    )
    assert run_sync(read_prefix(dc='DC1', pack='FITOUT', doc_type='AUT')) == f'{PROJECT}-DC1-FITOUT-DRT-AUT', (
        'FITOUT 的编号必须带 FITOUT 段'
    )


def test_t2_kind_is_part_of_the_sequence_key() -> None:
    """AUT / QIN / QTN 是三条独立的序列，互不吃号"""
    aut = run_sync(_take_sequentially(dc=TEST_DC, pack='MAIN', kind='AUT', times=2))
    qin = run_sync(_take_sequentially(dc=TEST_DC, pack='MAIN', kind='QIN', times=1))
    qtn = run_sync(_take_sequentially(dc=TEST_DC, pack='MAIN', kind='QTN', times=1))

    assert aut == [_expected(TEST_DC, 'MAIN', 'AUT', n) for n in (1, 2)], aut
    assert qin == [_expected(TEST_DC, 'MAIN', 'QIN', 1)], 'QIN 被 AUT 吃了号'
    assert qtn == [_expected(TEST_DC, 'MAIN', 'QTN', 1)], 'QTN 被 AUT 吃了号'


# ─── T3：历史号接续 ──────────────────────────────────────────────────────────────


def test_t3_seeded_next_val_equals_history_max_plus_one() -> None:
    """种子里的 `next_val` = 历史最大号 + 1（10 条 AUT 序列逐条核）

    这是 T3 的**根**：种子值就是「从哪一号接着发」的唯一声明。少一 = 重发历史号，
    多一 = 中间空一号。两种都不报错，只会在对账时被甲方发现。
    """
    for (dc, pack), history_max in HISTORICAL_AUT_MAX.items():
        actual = run_sync(read_next_val(dc=dc, pack=pack, doc_type='AUT'))
        assert actual == history_max + 1, f'{dc}/{pack}/AUT 的种子 next_val={actual}，应为 {history_max + 1}'


def test_t3_qin_and_qtn_have_no_history_and_start_at_one() -> None:
    """报价类（QIN / QTN）没有历史单，全部从 001 起"""
    for dc in SEEDED_DCS:
        for pack in PACKS:
            for kind in ('QIN', 'QTN'):
                assert run_sync(read_next_val(dc=dc, pack=pack, doc_type=kind)) == 1, f'{dc}/{pack}/{kind} 不是从 1 起'


def test_t3_numbers_continue_after_history_and_never_reuse_it() -> None:
    """DC1/MAIN/AUT 历史最大 = 003 → 装上新系统后第一批是 004，永远不回 001–003

    「历史号还被占着」这件事由**业务表**的唯一索引兜（`pm_si` 在 M3 建）。M1 没有
    业务表，所以这里等价地钉两件：① 起点是 004；② 连续三次生成都不落在历史区间，
    计数器推进到 7。
    """
    dc, pack, kind = 'DC1', 'MAIN', 'AUT'
    history_max = HISTORICAL_AUT_MAX[dc, pack]

    numbers = run_sync(_take_sequentially(dc=dc, pack=pack, kind=kind, times=3))

    assert numbers == [_expected(dc, pack, kind, history_max + offset) for offset in (1, 2, 3)], numbers
    historical = {_expected(dc, pack, kind, seq) for seq in range(1, history_max + 1)}
    reused = sorted(set(numbers) & historical)
    assert not reused, f'重发了历史号：{reused}（业务表唯一索引会在提交时报 500，那是最后一道闸）'
    assert run_sync(read_next_val(dc=dc, pack=pack, doc_type=kind)) == history_max + 4


# ─── 预览（`GET /pm/doc-seq/next` 底层的 service 方法）────────────────────────────


async def _peek(*, dc: str, pack: str, kind: str) -> str:
    """预览下一个号（不消耗），走接口底层同一个 service 方法"""
    engine = create_database_async_engine(get_database_url(unittest=True))
    try:
        async with create_database_async_session(engine)() as db:
            return await doc_seq_service.peek_number(db, project=PROJECT, dc=dc, pack=pack, doc_type=kind)
    finally:
        await engine.dispose()


def test_preview_next_number_does_not_consume() -> None:
    """`peek_number` 只预览、不消耗 —— 否则「新建单据」页每刷新一次就空一个号

    两步：① 未建行时预览返回 001 且不建行；② 取过一个号后预览返回下一个、计数器不动。
    """
    # ① 未建行：预览 001，且不建行（行还不存在）
    assert run_sync(_peek(dc=TEST_DC, pack='MAIN', kind='AUT')) == _expected(TEST_DC, 'MAIN', 'AUT', 1)
    assert run_sync(read_next_val(dc=TEST_DC, pack='MAIN', doc_type='AUT')) is None

    # ② 取一个号后（next_val=2）：预览 002，计数器停在 2（没被预览推进）
    run_sync(_take_sequentially(dc=TEST_DC, pack='MAIN', kind='AUT', times=1))
    assert run_sync(_peek(dc=TEST_DC, pack='MAIN', kind='AUT')) == _expected(TEST_DC, 'MAIN', 'AUT', 2)
    assert run_sync(read_next_val(dc=TEST_DC, pack='MAIN', doc_type='AUT')) == 2
