"""M5.1 收口：工作量 code 必填/不可改、WORK 行改价留痕、报出单 1:1 反向唯一。

三条都是 M5 交付后核出来的口径差异：

1. `pm_work_item.code` 从可空改**必填**（可空唯一键在三种方言上都允许多个 NULL，
   等于「编号」这个约束形同虚设）。Update DTO 里仍然没有它 —— 创建后不可改。
2. WORK 行改价也要进 `pm_price_history`（`work_item_id` + `material_id=NULL`），
   否则报出单上标着 `price_changed` 却查不到「从多少改到多少」。
3. 一张报入单只能生成一张报出单：再点一次必须报 400 且**说出已有的那张单号**，
   不是 500、不是静默再生成一张（那会让业主收到两份不同的报价）。

服务层直连 DB（同 `test_m5_quote_out.py`），用假 DC `DCO` 避开种子与其它测试。
"""

from __future__ import annotations

import asyncio

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from pydantic import ValidationError
from sqlalchemy import select, text

from backend.common.exception import errors
from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.materials.model.price_history import PmPriceHistory
from backend.plugin.pm.model import PmQuote, PmQuoteItem, PmWorkItem
from backend.plugin.pm.schema.quote import UpdatePmQuoteItemParam
from backend.plugin.pm.schema.work_item import CreatePmWorkItemParam, UpdatePmWorkItemParam
from backend.plugin.pm.service.quote_out_service import quote_out_service
from backend.plugin.pm.service.quote_service import QuoteLine, match_lines, quote_service

if TYPE_CHECKING:
    from collections.abc import Iterator

TEST_DC = 'DCO'


def purge() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await db.execute(text('DELETE FROM pm_quote_item'))
                await db.execute(text('DELETE FROM pm_quote'))
                await db.execute(text('DELETE FROM pm_work_item'))
                await db.execute(text('DELETE FROM pm_price_history'))
                await db.execute(text(f"DELETE FROM pm_doc_seq WHERE dc = '{TEST_DC}'"))
        finally:
            await engine.dispose()

    asyncio.run(_run())


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    purge()
    yield
    purge()


async def _confirm_in(db, *, lines: list[QuoteLine]) -> PmQuote:
    quote = await quote_service.create_quote(db, direction='IN', dc=TEST_DC, pack='MAIN')
    matched = await match_lines(db, lines)
    return await quote_service.confirm_quote(
        db, quote.id, lines=matched, currency='RMB', confirmed_by='测试员', operator_id=None, operator_name='测试员'
    )


def _line(*, name: str, qty: str = '1', unit_price: str, item_type: str = 'MATERIAL', unit: str = '项') -> QuoteLine:
    # 旧格式语义：单一综合价 → 材料行归材料列、人工行归人工列，另一列 0
    material_unit_price = unit_price if item_type == 'MATERIAL' else '0'
    labor_unit_price = unit_price if item_type == 'WORK' else '0'
    return QuoteLine(
        line_no=None,
        row_no=1,
        item_type=item_type,
        name=name,
        spec=None,
        brand=None,
        unit=unit,
        qty=Decimal(qty),
        unit_price=Decimal(unit_price),
        amount=(Decimal(qty) * Decimal(unit_price)).quantize(Decimal('0.0001')),
        remark=None,
        delivery=None,
        material_id=None,
        match_state='MATCHED',
        material_unit_price=Decimal(material_unit_price),
        labor_unit_price=Decimal(labor_unit_price),
    )


async def _items(db, quote_id: int) -> list[PmQuoteItem]:
    return list(
        (await db.scalars(select(PmQuoteItem).where(PmQuoteItem.quote_id == quote_id, PmQuoteItem.deleted == 0))).all()
    )


async def _make_work_item(db, *, code: str = 'WK-901', discipline: str | None = '弱电') -> PmWorkItem:
    work = PmWorkItem(code=code, name_cn='桥架安装', discipline=discipline, unit='米', in_price=Decimal('80.0000'))
    db.add(work)
    await db.flush()
    return work


# ─── 1) 工作量 code：创建必填、更新不可改 ────────────────────────────────────────


def test_work_item_code_is_required_on_create() -> None:
    """`code` 缺省必须直接校验失败 —— 否则可空唯一键 + 多个 NULL = 编号约束形同虚设。"""
    with pytest.raises(ValidationError):
        CreatePmWorkItemParam(name_cn='没编号的工序')  # type: ignore[call-arg]

    ok = CreatePmWorkItemParam(code='WK-001', name_cn='有编号的工序')
    assert ok.code == 'WK-001'
    # `dc` / `discipline` 可以不给（口径：除 code + name_cn 外全 nullable）
    assert ok.dc is None and ok.discipline is None


def test_work_item_code_cannot_be_updated() -> None:
    """Update DTO 里没有 `code` —— 靠契约关闭，不靠前端禁用输入框（同 `dept.code`）。"""
    assert 'code' not in UpdatePmWorkItemParam.model_fields


def test_work_item_rows_accept_nullable_dc_and_discipline() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                work = await _make_work_item(db, code='WK-902', discipline=None)
                assert work.dc is None
                assert work.discipline is None
                assert work.code == 'WK-902'
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── 2) WORK 行改价写价格历史 ───────────────────────────────────────────────────


def test_work_line_price_change_writes_history_with_work_item_id() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                work = await _make_work_item(db, code='WK-903')
                in_quote = await _confirm_in(db, lines=[_line(name='桥架安装', unit_price='80', item_type='WORK')])

                # M4 的 confirm 没把 WORK 行挂到主数据上，这里直接补，模拟「工作量行已关联」
                in_item = (await _items(db, in_quote.id))[0]
                in_item.work_item_id = work.id
                await db.flush()

                out_quote = await quote_out_service.generate_out(db, in_quote.id)
                out_item = (await _items(db, out_quote.id))[0]
                assert out_item.work_item_id == work.id, 'WORK 行的 work_item_id 应随生成复制到报出单'

                await quote_out_service.update_items(
                    db,
                    out_quote.id,
                    items=[UpdatePmQuoteItemParam(id=out_item.id, labor_unit_price=Decimal('120.0000'))],
                    operator_id=None,
                    operator_name='测试员',
                )
                await db.flush()

                rows = list(
                    (await db.scalars(select(PmPriceHistory).where(PmPriceHistory.source_id == out_item.id))).all()
                )
                assert len(rows) == 1, 'WORK 行改价必须写一条价格历史（M5 时漏了）'
                history = rows[0]
                assert history.work_item_id == work.id
                assert history.material_id is None, '工作量行没有材料主数据，material_id 必须为空'
                assert history.old_value == Decimal('80.0000')
                assert history.new_value == Decimal('120.0000')
                assert history.source_no == out_quote.quote_no
                assert history.source_type == 'QUOTE'
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_material_line_still_writes_history_with_material_id() -> None:
    """回归：MATERIAL 行的留痕不能被上面那条改动带偏（仍记 material_id、work_item_id 为空）。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                from backend.plugin.materials.model.material import PmMaterial

                material = PmMaterial(
                    kind='PLC',
                    category='BMS控制柜',
                    name_cn='留痕材料',
                    name_en='trace material',
                    unit='台/件',
                    in_price=Decimal('10.0000'),
                    code='MAT-902',
                )
                db.add(material)
                await db.flush()

                in_quote = await _confirm_in(db, lines=[_line(name='留痕材料', unit_price='10')])
                out_quote = await quote_out_service.generate_out(db, in_quote.id)
                out_item = (await _items(db, out_quote.id))[0]
                assert out_item.material_id == material.id

                await quote_out_service.update_items(
                    db,
                    out_quote.id,
                    items=[UpdatePmQuoteItemParam(id=out_item.id, material_unit_price=Decimal('12.0000'))],
                    operator_id=None,
                    operator_name='测试员',
                )
                await db.flush()

                rows = list(
                    (await db.scalars(select(PmPriceHistory).where(PmPriceHistory.source_id == out_item.id))).all()
                )
                assert len(rows) == 1
                assert rows[0].material_id == material.id
                assert rows[0].work_item_id is None
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── 3) 1:1 反向唯一 ────────────────────────────────────────────────────────────


def test_generate_out_twice_is_rejected_and_names_the_existing_quote() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                in_quote = await _confirm_in(db, lines=[_line(name='不可重复生成', unit_price='30')])
                first = await quote_out_service.generate_out(db, in_quote.id)
                assert first.source_quote_id == in_quote.id

                with pytest.raises(errors.RequestError) as exc:
                    await quote_out_service.generate_out(db, in_quote.id)
                message = str(exc.value.msg)
                assert first.quote_no in message, f'报错必须说出已有的报出单号，实际：{message}'

                outs = list(
                    (
                        await db.scalars(
                            select(PmQuote).where(
                                PmQuote.source_quote_id == in_quote.id,
                                PmQuote.deleted == 0,
                            )
                        )
                    ).all()
                )
                assert len(outs) == 1, '拒绝之后不该多出一张报出单'
        finally:
            await engine.dispose()

    asyncio.run(_run())
