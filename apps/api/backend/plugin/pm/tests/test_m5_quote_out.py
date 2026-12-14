"""M5 · 报出报价单：由 IN 生成（1:1）+ 加价率 + 逐项改价 + 确认锁定 + 出件。

- **服务层直连 DB**（不经 HTTP）：generate-out / 改价 / 确认是 M5 的风险点，落在 service 层才看得见。
- **快照不变量**：生成后改 IN 材料价 → OUT 行快照不变。
- **加价率**：未配置 → 0% + `markup_rate=NULL`（显式「未配置」）；配置 15% → 单价 = 报入 × 1.15。
- **改价留痕**：手工改行价 → `price_changed=True` + `pm_price_history` +1 行、`source_no=报出单号`。
- **发送锁定**：发送（SENT）后改行 → 明确报错；确认（CONFIRMED）后仍可改（M5.2 放开）。
- **出件**：两 sheet（Materials / Works），单价列是报出价。
"""

from __future__ import annotations

import asyncio
import json

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from sqlalchemy import select, text

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.config.model import Config
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.model.price_history import PmPriceHistory
from backend.plugin.pm.model import PmQuote, PmQuoteItem, PmWorkItem
from backend.plugin.pm.service.quote_export import build_quote_xlsx
from backend.plugin.pm.service.quote_out_service import quote_out_service
from backend.plugin.pm.service.quote_service import QuoteLine, match_lines, quote_service

if TYPE_CHECKING:
    from collections.abc import Iterator

#: 独立的假 DC，避开 doc_seq / M4 测试与种子的 DC1–DC5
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
                await db.execute(text('DELETE FROM pm_material'))
                await db.execute(text(f"DELETE FROM pm_doc_seq WHERE dc = '{TEST_DC}'"))
                await db.execute(text("DELETE FROM sys_config WHERE key LIKE 'PM_MARKUP_%'"))
        finally:
            await engine.dispose()

    asyncio.run(_run())


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    purge()
    yield
    purge()


async def _make_material(
    db, *, name_cn: str, in_price: str, code: str | None = None, category: str = 'BMS控制柜'
) -> PmMaterial:
    material = PmMaterial(
        kind='PLC',
        category=category,
        name_cn=name_cn,
        name_en=name_cn,
        unit='台/件',
        in_price=Decimal(in_price),
        code=code,
    )
    db.add(material)
    await db.flush()
    return material


async def _confirm_in(db, *, dc: str = TEST_DC, lines: list[QuoteLine], pack: str = 'MAIN') -> PmQuote:
    quote = await quote_service.create_quote(db, direction='IN', dc=dc, pack=pack)
    matched = await match_lines(db, lines)  # 按名称把 material_id 落上（同 M4 测试）
    return await quote_service.confirm_quote(
        db, quote.id, lines=matched, currency='RMB', confirmed_by='测试员', operator_id=None, operator_name='测试员'
    )


def _line(*, name: str, qty: str = '1', unit_price: str, item_type: str = 'MATERIAL') -> QuoteLine:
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
        unit=None,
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


async def _set_markup(db, key: str, mapping: dict[str, str]) -> None:
    db.add(Config(name=key, type='PM', key=key, value=json.dumps(mapping, ensure_ascii=False), is_frontend=True))
    await db.flush()


# ─── 生成：行数一致 + 快照 + source_item_id + in_price_snapshot ──────────────────


def test_generate_out_copies_lines_with_snapshots_and_source_item_id() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='快照材料', in_price='100.0000', code='MAT-901')
                in_quote = await _confirm_in(db, lines=[_line(name='快照材料', qty='2', unit_price='100')])
                # 找到 IN 行并挂 material_id（confirm 已按名字快照，这里直接生成即可）
                in_items = await _items(db, in_quote.id)
                assert len(in_items) == 1

                out_quote = await quote_out_service.generate_out(db, in_quote.id)
                assert out_quote.direction == 'OUT'
                assert out_quote.status == 'DRAFT'
                assert out_quote.quote_no.startswith(f'BKK03-{TEST_DC}-DRT-QTN-'), out_quote.quote_no

                out_items = await _items(db, out_quote.id)
                assert len(out_items) == len(in_items), 'OUT 行数应等于 IN 行数'
                src, dst = in_items[0], out_items[0]
                assert dst.source_item_id == src.id, 'source_item_id 应记对应 IN 行'
                assert dst.name_snapshot == src.name_snapshot
                assert dst.code_snapshot == src.code_snapshot
                assert dst.unit == src.unit
                assert dst.in_price_snapshot == Decimal('100.0000'), 'in_price_snapshot = 生成那一刻报入价'
                # 未配置加价率 → 报出价 = 报入价、markup_rate=NULL（显式「未配置」）
                assert dst.markup_rate is None
                assert dst.unit_price == Decimal('100.0000')
                assert dst.price_changed is False
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_out_snapshot_survives_in_price_change() -> None:
    """生成 OUT 后改 IN 材料价 → OUT 行快照（in_price_snapshot / unit_price）不变。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                material = await _make_material(db, name_cn='不变量材料', in_price='50.0000')
                in_quote = await _confirm_in(db, lines=[_line(name='不变量材料', qty='1', unit_price='50')])
                out_quote = await quote_out_service.generate_out(db, in_quote.id)
                out_items = await _items(db, out_quote.id)

                material.in_price = Decimal('999.0000')
                await db.flush()

                await db.refresh(out_items[0])
                assert out_items[0].in_price_snapshot == Decimal('50.0000'), '改 IN 价后 OUT 报入价快照不该变'
                assert out_items[0].unit_price == Decimal('50.0000'), '改 IN 价后 OUT 报出价不该变'
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── 加价率 ───────────────────────────────────────────────────────────────────────


def test_markup_configured_15_percent() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='加价材料', in_price='100.0000', category='BMS控制柜')
                await _set_markup(db, 'PM_MARKUP_MATERIAL', {'BMS控制柜': '15'})
                in_quote = await _confirm_in(db, lines=[_line(name='加价材料', qty='2', unit_price='100')])
                out_quote = await quote_out_service.generate_out(db, in_quote.id)

                out_items = await _items(db, out_quote.id)
                item = out_items[0]
                assert item.markup_rate == Decimal('15.0000'), item.markup_rate
                assert item.unit_price == Decimal('115.0000'), '100 × 1.15 = 115（4 位小数）'
                assert item.amount == Decimal('230.0000'), '金额后端算 = 2 × 115'
                assert out_quote.total_amount == Decimal('230.0000')
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_markup_unconfigured_falls_back_to_zero_with_flag() -> None:
    """类别没匹配上 / 未配置 → 0% + markup_rate=NULL（不能长得像已加过价）。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='未配置材料', in_price='80.0000', category='未知类别')
                await _set_markup(db, 'PM_MARKUP_MATERIAL', {'BMS控制柜': '15'})  # 只有别的类别配了
                in_quote = await _confirm_in(db, lines=[_line(name='未配置材料', qty='1', unit_price='80')])
                out_quote = await quote_out_service.generate_out(db, in_quote.id)

                item = (await _items(db, out_quote.id))[0]
                assert item.markup_rate is None, '没匹配上类别 → markup_rate=NULL（未配置）'
                assert item.unit_price == Decimal('80.0000'), '0% 加价'
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── 手工改价 + 留痕 + 确认锁定 ─────────────────────────────────────────────────


def test_edit_line_price_writes_history_and_marks_changed() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='改价材料', in_price='100.0000', code='MAT-902')
                in_quote = await _confirm_in(db, lines=[_line(name='改价材料', qty='1', unit_price='100')])
                out_quote = await quote_out_service.generate_out(db, in_quote.id)
                item = (await _items(db, out_quote.id))[0]

                from backend.plugin.pm.schema.quote import UpdatePmQuoteItemParam

                await quote_out_service.update_items(
                    db,
                    out_quote.id,
                    items=[UpdatePmQuoteItemParam(id=item.id, material_unit_price=Decimal(120))],
                    operator_id=1,
                    operator_name='改价员',
                )

                await db.refresh(item)
                assert item.unit_price == Decimal('120.0000')
                assert item.price_changed is True

                history = list((await db.scalars(select(PmPriceHistory))).all())
                assert len(history) == 1, '改价写一行历史'
                assert history[0].field == 'out_price'
                assert history[0].old_value == Decimal('100.0000')
                assert history[0].new_value == Decimal('120.0000')
                assert history[0].source_type == 'QUOTE'
                assert history[0].source_no == out_quote.quote_no, 'source_no = 报出单号'
                assert history[0].material_id == item.material_id
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_edit_after_confirm_allowed_and_after_sent_raises() -> None:
    """状态机：确认（CONFIRMED）后仍可改行，发送（SENT）后才锁定。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='锁定材料', in_price='100.0000')
                in_quote = await _confirm_in(db, lines=[_line(name='锁定材料', qty='1', unit_price='100')])
                out_quote = await quote_out_service.generate_out(db, in_quote.id)
                item = (await _items(db, out_quote.id))[0]

                # CONFIRMED 仍可改（M5.2 放开：增删改只拦 SENT）
                await quote_out_service.confirm_out(db, out_quote.id, confirmed_by='测试员')
                from backend.plugin.pm.schema.quote import UpdatePmQuoteItemParam

                await quote_out_service.update_items(
                    db,
                    out_quote.id,
                    items=[UpdatePmQuoteItemParam(id=item.id, material_unit_price=Decimal(110))],
                    operator_id=1,
                    operator_name='x',
                )
                await db.refresh(item)
                assert item.unit_price == Decimal('110.0000'), 'CONFIRMED 后改价仍应生效'

                # SENT 后锁定
                from backend.common.exception.errors import RequestError
                from backend.plugin.pm.enums import PmQuoteStatus

                out_quote.status = PmQuoteStatus.sent.value
                await db.flush()
                with pytest.raises(RequestError, match='已发送'):
                    await quote_out_service.update_items(
                        db,
                        out_quote.id,
                        items=[UpdatePmQuoteItemParam(id=item.id, material_unit_price=Decimal(999))],
                        operator_id=1,
                        operator_name='x',
                    )
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── 出件：两 sheet、单价列是报出价 ───────────────────────────────────────────────


def test_export_has_two_sheets_with_out_price() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='出件材料', in_price='100.0000', category='BMS控制柜')
                await _set_markup(db, 'PM_MARKUP_MATERIAL', {'BMS控制柜': '15'})
                in_quote = await _confirm_in(db, lines=[_line(name='出件材料', qty='2', unit_price='100')])
                out_quote = await quote_out_service.generate_out(db, in_quote.id)

                raw = build_quote_xlsx(out_quote, await _items(db, out_quote.id))
                import io

                from openpyxl import load_workbook

                wb = load_workbook(io.BytesIO(raw))
                assert wb.sheetnames == ['Materials', 'Works'], wb.sheetnames
                ws = wb['Materials']
                # 表头：序号/名称/规格/品牌/单位/数量/材料单价/人工单价/综合单价/合计（M5.2 拆三列）
                headers = [ws.cell(row=1, column=c).value for c in range(1, 11)]
                assert headers[6] == '材料单价', headers
                assert headers[7] == '人工单价', headers
                assert headers[8] == '综合单价', headers
                # 数据行第 2 行：材料单价（第 7 列）= 报出价 115、人工单价（第 8 列）= 0、综合价（第 9 列）= 115
                assert ws.cell(row=2, column=7).value == '115.0000', ws.cell(row=2, column=7).value
                assert ws.cell(row=2, column=8).value == '0.0000', ws.cell(row=2, column=8).value
                assert ws.cell(row=2, column=9).value == '115.0000', ws.cell(row=2, column=9).value
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_generate_out_applies_markup_to_both_price_columns() -> None:
    """报出两列各自加价：材料 × (1+材料率)、人工 × (1+人工率)，快照各自落。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='两列材料', in_price='100.0000', code='MAT-911', category='BMS控制柜')
                db.add(
                    PmWorkItem(
                        code='WK-911', name_cn='两列人工', discipline='弱电', unit='项', in_price=Decimal('50.0000')
                    )
                )
                await db.flush()
                await _set_markup(db, 'PM_MARKUP_MATERIAL', {'BMS控制柜': '15'})
                await _set_markup(db, 'PM_MARKUP_WORK', {'弱电': '10'})

                in_quote = await _confirm_in(
                    db,
                    lines=[
                        _line(name='两列材料', qty='1', unit_price='100', item_type='MATERIAL'),
                        _line(name='两列人工', qty='1', unit_price='50', item_type='WORK'),
                    ],
                )
                out_quote = await quote_out_service.generate_out(db, in_quote.id)
                rows = {r.name_snapshot: r for r in await _items(db, out_quote.id)}

                mat = rows['两列材料']
                assert mat.material_unit_price == Decimal('115.0000'), '材料 100 × 1.15'
                assert mat.labor_unit_price == Decimal('0.0000')
                assert mat.unit_price == Decimal('115.0000')
                assert mat.markup_rate == Decimal('15.0000')
                assert mat.labor_markup_rate is None, '材料行人工加价率未配置 → NULL'
                assert mat.in_price_snapshot == Decimal('100.0000')

                work = rows['两列人工']
                assert work.labor_unit_price == Decimal('55.0000'), '人工 50 × 1.10'
                assert work.material_unit_price == Decimal('0.0000')
                assert work.unit_price == Decimal('55.0000')
                assert work.labor_markup_rate == Decimal('10.0000')
                assert work.markup_rate is None
                assert work.labor_in_price_snapshot == Decimal('50.0000'), '生成那一刻的人工报入价快照'
        finally:
            await engine.dispose()

    asyncio.run(_run())
