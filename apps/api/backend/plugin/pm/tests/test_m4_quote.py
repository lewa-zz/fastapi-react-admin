"""M4 · 报入报价单：四态匹配（T5）+ 不确认不写库（T7）+ 快照（T9）+ 自动合并（T10）。

- **服务层直连 DB**（不经 HTTP）：匹配 / 合并 / 确认是 M4 的风险点，落在 service 层才
  看得见（同 `test_price_history.py` 的 service 测试）。数据库是 `fba_test`
  （`get_database_url(unittest=True)`）。
- **T10 是纯函数**：`merge_lines` 不碰 DB，直接喂三行同料，断言合并后的数量 / 加权均价 / merge_note。
- 收尾硬删：`pm_quote_item` / `pm_quote` / `pm_material` / `pm_price_history` 都是「建了东西」
  的，清理进 fixture teardown（不是测试体最后一行）。
"""

from __future__ import annotations

import asyncio

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from sqlalchemy import select, text

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.model.price_history import PmPriceHistory
from backend.plugin.pm.enums import PmMatchState, PmQuoteStatus
from backend.plugin.pm.model import PmQuote, PmQuoteItem, PmWorkItem
from backend.plugin.pm.service.quote_parser import parse_xlsx
from backend.plugin.pm.service.quote_service import QuoteLine, match_lines, merge_lines, quote_service

if TYPE_CHECKING:
    from collections.abc import Iterator

#: 独立的假 DC，避开 doc_seq 测试与种子的 DC1–DC5
TEST_DC = 'DCQ'


def purge() -> None:
    """硬删 M4 会写的表 + 假 DC 的序列行（接口删除是逻辑删除，唯一约束还占着）。"""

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
        finally:
            await engine.dispose()

    asyncio.run(_run())


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    purge()
    yield
    purge()


def line(
    *,
    name: str,
    item_type: str | None = 'MATERIAL',
    qty: str | None = '1',
    unit_price: str | None = None,
    spec: str | None = None,
    material_id: int | None = None,
    match_state: str | None = None,
    unit: str | None = None,
    material_unit_price: str | None = None,
    labor_unit_price: str | None = None,
    work_item_id: int | None = None,
    labor_match_state: str | None = None,
) -> QuoteLine:
    """造一行（金额由服务层算）。unit_price 是综合价；没单独传两列价时按旧格式语义回退：
    材料行综合价归材料列、人工列 0；人工行归人工列、材料列 0。"""
    amount = None
    if qty is not None and unit_price is not None:
        amount = (Decimal(qty) * Decimal(unit_price)).quantize(Decimal('0.0001'))
    # 旧格式语义：单一综合价 → 材料行归材料列、人工行归人工列，另一列填 0
    if item_type == 'MATERIAL' and material_unit_price is None:
        material_unit_price = unit_price
        labor_unit_price = labor_unit_price or '0'
    elif item_type == 'WORK' and labor_unit_price is None:
        labor_unit_price = unit_price
        material_unit_price = material_unit_price or '0'
    return QuoteLine(
        line_no=None,
        row_no=1,
        item_type=item_type,
        name=name,
        spec=spec,
        brand=None,
        unit=unit,
        qty=Decimal(qty) if qty is not None else None,
        unit_price=Decimal(unit_price) if unit_price is not None else None,
        amount=amount,
        remark=None,
        delivery=None,
        material_id=material_id,
        match_state=match_state,
        material_unit_price=Decimal(material_unit_price) if material_unit_price is not None else None,
        labor_unit_price=Decimal(labor_unit_price) if labor_unit_price is not None else None,
        work_item_id=work_item_id,
        labor_match_state=labor_match_state,
    )


async def _make_material(
    db, *, name_cn: str, in_price: str | None = None, code: str | None = None, unit: str = '台/件'
) -> PmMaterial:
    material = PmMaterial(
        kind='PLC',
        category='BMS控制柜',
        name_cn=name_cn,
        name_en=name_cn,
        unit=unit,
        in_price=Decimal(in_price) if in_price is not None else None,
        code=code,
    )
    db.add(material)
    await db.flush()
    return material


async def _make_quote(db, *, direction: str = 'IN') -> PmQuote:
    quote = await quote_service.create_quote(db, direction=direction, dc=TEST_DC, pack='MAIN')
    return quote


async def _items(db, quote_id: int) -> list[PmQuoteItem]:
    return list(
        (await db.scalars(select(PmQuoteItem).where(PmQuoteItem.quote_id == quote_id, PmQuoteItem.deleted == 0))).all()
    )


# ─── T5：四态各命中一行且 match_state 落库 ──────────────────────────────────────


def test_t5_four_match_states_are_persisted() -> None:
    """四行分别命中 MATCHED / PRICE_UPDATE / PRICE_CONFLICT / NO_MATERIAL，确认后落库。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='四态-匹配材料', in_price='10.0000')
                await _make_material(db, name_cn='四态-更新材料', in_price=None)
                await _make_material(db, name_cn='四态-冲突材料', in_price='30.0000')
                quote = await _make_quote(db)

                lines = await match_lines(
                    db,
                    [
                        line(name='四态-匹配材料', unit_price='10'),
                        line(name='四态-更新材料', unit_price='20'),
                        line(name='四态-冲突材料', unit_price='40'),
                        line(name='四态-缺失材料', unit_price='50'),
                    ],
                )
                states = {ln.name: ln.match_state for ln in lines}
                assert states['四态-匹配材料'] == PmMatchState.matched.value
                assert states['四态-更新材料'] == PmMatchState.price_update.value
                assert states['四态-冲突材料'] == PmMatchState.price_conflict.value
                assert states['四态-缺失材料'] == PmMatchState.no_material.value

                await quote_service.confirm_quote(
                    db,
                    quote.id,
                    lines=lines,
                    currency='RMB',
                    confirmed_by='测试员',
                    operator_id=None,
                    operator_name='测试员',
                )

                rows = await _items(db, quote.id)
                by_name = {r.name_snapshot: r for r in rows}
                assert by_name['四态-匹配材料'].match_state == 'MATCHED'
                assert by_name['四态-更新材料'].match_state == 'PRICE_UPDATE'
                assert by_name['四态-冲突材料'].match_state == 'PRICE_CONFLICT'
                assert by_name['四态-缺失材料'].match_state == 'NO_MATERIAL'
                # 缺失材料行不挂材料、不建材料
                assert by_name['四态-缺失材料'].material_id is None
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── T7：只解析不确认 → 材料价不动、pm_price_history 0 行 ───────────────────────


def test_t7_parse_without_confirm_does_not_write() -> None:
    """匹配（零副作用）后不确认 → 材料价一动不动、pm_price_history 0 行。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                material = await _make_material(db, name_cn='四态-更新材料', in_price=None)
                quote = await _make_quote(db)

                await match_lines(db, [line(name='四态-更新材料', unit_price='20')])

                await db.refresh(material)
                assert material.in_price is None, '只匹配不该动材料价'
                history = list((await db.scalars(select(PmPriceHistory))).all())
                assert history == [], '只匹配不该写价格历史'
                assert not await _items(db, quote.id), '只匹配不该写行'
                assert quote.status == PmQuoteStatus.draft.value
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── T9：确认后改主数据 → 行内快照不变 ──────────────────────────────────────────


def test_t9_snapshot_survives_master_change() -> None:
    """确认后改材料名 / 价 → 行内 name_snapshot / unit_price / in_price_snapshot 不变。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                material = await _make_material(db, name_cn='原名称', in_price='100.0000')
                quote = await _make_quote(db)
                lines = await match_lines(db, [line(name='原名称', unit_price='100')])
                await quote_service.confirm_quote(
                    db,
                    quote.id,
                    lines=lines,
                    currency='RMB',
                    confirmed_by='测试员',
                    operator_id=None,
                    operator_name='测试员',
                )
                rows = await _items(db, quote.id)
                item = rows[0]
                assert item.name_snapshot == '原名称'
                assert item.unit_price == Decimal('100.0000')

                # 改主数据：名字 + 报入价都变
                material.name_cn = '改后的名称'
                material.in_price = Decimal('999.0000')
                await db.flush()

                await db.refresh(item)
                assert item.name_snapshot == '原名称', '改名后快照不该变'
                assert item.unit_price == Decimal('100.0000'), '改价后行内单价不该变'
                assert item.in_price_snapshot == Decimal('100.0000'), '改价后报入价快照不该变'
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── T10：三行同料自动合并（加权均价）──────────────────────────────────────────


def test_t10_merge_same_material_weighted_average() -> None:
    """三行同料（12.50/13.00/12.80，数量 2/3/5）→ 一行：数量 10、单价 Σ金额÷10、merge_note 有原文。"""

    def _run() -> None:
        three = [
            line(name='同料', qty='2', unit_price='12.50', material_id=1, match_state='PRICE_UPDATE'),
            line(name='同料', qty='3', unit_price='13.00', material_id=1, match_state='PRICE_UPDATE'),
            line(name='同料', qty='5', unit_price='12.80', material_id=1, match_state='PRICE_UPDATE'),
        ]
        merged = merge_lines(three)
        assert len(merged) == 1, f'三行同料应合并成一行，实际 {len(merged)} 行'
        row = merged[0]
        assert row.qty == Decimal(10), row.qty
        # Σ金额 = 12.50*2 + 13.00*3 + 12.80*5 = 128；128 ÷ 10 = 12.8000
        assert row.unit_price == Decimal('12.8000'), row.unit_price
        assert row.amount == Decimal('128.0000'), row.amount
        assert row.merge_note == '原 3 行已合并（12.50 / 13.00 / 12.80）', row.merge_note


def test_t10_merge_zero_qty_uses_highest_price() -> None:
    """数量合计为 0/缺失 → 取最高单价（不低报）。"""

    three = [
        line(name='同料', qty=None, unit_price='12.50', material_id=1),
        line(name='同料', qty='0', unit_price='13.00', material_id=1),
        line(name='同料', qty=None, unit_price='11.00', material_id=1),
    ]
    merged = merge_lines(three)
    assert len(merged) == 1
    assert merged[0].unit_price == Decimal('13.00'), '数量缺失取最高单价'


def test_merge_does_not_touch_unmatched_or_work_lines() -> None:
    """NO_MATERIAL（material_id=None）与 WORK 行不合并，逐行保留。"""
    lines = [
        line(name='缺失A', material_id=None, match_state='NO_MATERIAL'),
        line(name='缺失A', material_id=None, match_state='NO_MATERIAL'),
        line(name='施工行', item_type='WORK'),
        line(name='同料', qty='1', unit_price='1', material_id=2),
    ]
    merged = merge_lines(lines)
    assert len(merged) == 4, '缺失行与 WORK 行不该合并'


# ─── 解析器：分节行切段 + 币种 + 合并单元格/公式的边界（真实单据口径）────────────


def _sample_xlsx() -> bytes:
    """造一份和真实单据同构的 xlsx：标题行 + 表头（带换行/币种）+ 分节行 + 数据 + 小计 + 合计。"""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = '报价'
    ws.append(['BKK3 DC2 测试报价'])
    ws.append(['序号', '名称', '规格要求', '品牌', '单位', '数量', '综合单价\n（USD）', '合计\n（USD）', '备注'])
    ws.append(['一、材料费  Material'])
    ws.append(['1', '网线', '六类', 'iCONEC', '米', '100', '0.86', None, None])
    ws.append(['2', '配管', 'JDG20', '笑凯', '米', '50', '0.93', None, None])
    ws.append(['材料小计  Material Subtotal'])
    ws.append(['二、施工费  Construction'])
    ws.append(['1', '摄像机拆改', None, None, '个', '10', '91', None, None])
    ws.append(['工作量小计  Labour Subtotal'])
    ws.append(['合计  Total'])
    ws.append(['备注：以上单价与合价均以美元（USD）计'])
    import io

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_parse_xlsx_splits_sections_and_detects_currency() -> None:
    """分节行切段（材料/工作量）+ 表头币种识别 + 金额后端算（公式列不读）。"""
    parsed = parse_xlsx(_sample_xlsx())
    assert parsed.currency == 'USD'
    assert parsed.skipped_rows == 4  # 材料小计 + 工作量小计 + 合计 + 备注
    types = [ln.item_type for ln in parsed.lines]
    assert types == ['MATERIAL', 'MATERIAL', 'WORK'], types
    assert parsed.lines[0].name == '网线'
    assert parsed.lines[0].qty == Decimal(100)
    assert parsed.lines[0].unit_price == Decimal('0.86')
    assert parsed.lines[0].amount == Decimal('86.0000'), '金额 = 数量 × 单价（后端算）'


def test_parse_xlsx_new_two_price_format() -> None:
    """新格式一行两价：表头有「材料单价」+「人工单价」，综合单价 = 两者之和。"""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append([
        '序号',
        '品名',
        '规格/技术要求',
        '单位',
        '数量',
        '材料单价(CNY)',
        '材料合计',
        '人工单价(CNY)',
        '人工费合计',
        '合价(CNY)',
        '品牌',
        '货期',
        '备注',
    ])
    ws.append(['1', '网线', '六类', '米', '100', '0.86', None, '0.5', None, None, 'iCONEC', '7天', None])
    ws.append(['2', '摄像机拆改', None, '个', '10', None, None, '91', None, None, None, None, None])
    import io

    buf = io.BytesIO()
    wb.save(buf)

    parsed = parse_xlsx(buf.getvalue())
    assert parsed.currency == 'RMB'
    # 第一行：材料 + 人工都有
    assert parsed.lines[0].material_unit_price == Decimal('0.86')
    assert parsed.lines[0].labor_unit_price == Decimal('0.5')
    assert parsed.lines[0].unit_price == Decimal('1.36'), '综合价 = 材料 0.86 + 人工 0.5'
    assert parsed.lines[0].amount == Decimal('136.0000')
    # 第二行：纯人工（材料单价空 → 综合价 = 人工价）
    assert parsed.lines[1].material_unit_price is None
    assert parsed.lines[1].labor_unit_price == Decimal(91)
    assert parsed.lines[1].unit_price == Decimal(91)
    assert parsed.lines[1].amount == Decimal('910.0000')


def test_parse_xlsx_old_format_maps_section_to_two_prices() -> None:
    """旧格式（分节 + 单一综合单价）：材料节 → 材料列有值人工列 0；人工节反之。"""
    parsed = parse_xlsx(_sample_xlsx())
    # 材料节两行（网线 0.86 / 配管 0.93）
    assert parsed.lines[0].item_type == 'MATERIAL'
    assert parsed.lines[0].material_unit_price == Decimal('0.86')
    assert parsed.lines[0].labor_unit_price == Decimal(0), '材料节人工列填 0'
    assert parsed.lines[0].unit_price == Decimal('0.86'), '综合价 = 材料 0.86 + 人工 0'
    assert parsed.lines[1].material_unit_price == Decimal('0.93')
    assert parsed.lines[1].labor_unit_price == Decimal(0)
    # 人工节（摄像机拆改 91）
    assert parsed.lines[2].item_type == 'WORK'
    assert parsed.lines[2].material_unit_price == Decimal(0), '人工节材料列填 0'
    assert parsed.lines[2].labor_unit_price == Decimal(91)
    assert parsed.lines[2].unit_price == Decimal(91), '综合价 = 材料 0 + 人工 91'


def test_match_lines_separates_material_and_labor() -> None:
    """材料行判 match_state、人工行判 labor_match_state，两者互不影响。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='两列价-材料', in_price='10.0000', code='MAT-001', unit='米')
                db.add(PmWorkItem(code='WK-001', name_cn='两列价-人工', unit='个', in_price=Decimal(91)))
                await db.flush()

                lines = await match_lines(
                    db,
                    [
                        line(name='两列价-材料', unit='米', unit_price='10', item_type='MATERIAL'),
                        line(name='两列价-人工', unit='个', unit_price='91', item_type='WORK'),
                    ],
                )
                # 材料行：材料匹配到，人工不判
                assert lines[0].match_state == PmMatchState.matched.value
                assert lines[0].material_id is not None
                assert lines[0].labor_match_state is None
                assert lines[0].work_item_id is None
                # 人工行：人工匹配到，材料不判
                assert lines[1].labor_match_state == PmMatchState.matched.value
                assert lines[1].work_item_id is not None
                assert lines[1].match_state is None
                assert lines[1].material_id is None
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_match_unit_mismatch_leaves_amount_empty() -> None:
    """材料单位与单据行单位不一致 → UNIT_MISMATCH + 金额留空（不进 PRICE_CONFLICT）。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                # 主数据 unit=套、报入价 4314.24；单据行 unit=米、材料单价 0.86 —— 数量 4540 米
                await _make_material(db, name_cn='单位不一致材料', in_price='4314.24', unit='套')
                lines = await match_lines(
                    db,
                    [line(name='单位不一致材料', unit='米', unit_price='0.86', qty='4540', item_type='MATERIAL')],
                )
                assert lines[0].match_state == PmMatchState.unit_mismatch.value
                assert lines[0].amount is None, '单位不一致金额留空，不许直接乘出金额'
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_match_lines_handles_two_price_single_line() -> None:
    """一行两价（item_type 空、两列都有值）：材料 MATCHED + 人工 NO_MATERIAL 各自正确。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await _make_material(db, name_cn='一行两价材料', in_price='0.86', unit='米')
                lines = await match_lines(
                    db,
                    [
                        line(
                            name='一行两价材料',
                            unit='米',
                            item_type=None,
                            material_unit_price='0.86',
                            labor_unit_price='0.5',
                        )
                    ],
                )
                assert lines[0].match_state == PmMatchState.matched.value
                assert lines[0].material_id is not None
                assert lines[0].labor_match_state == PmMatchState.no_material.value, '人工没匹配到工作量 → NO_MATERIAL'
                assert lines[0].work_item_id is None
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_confirm_writes_work_item_in_price_when_price_update() -> None:
    """报入单确认：人工行 labor_match_state=PRICE_UPDATE → 写 work_item.in_price + 历史（work_item_id 非空）。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                # 人工主数据 in_price 为空 → 匹配到后判 PRICE_UPDATE
                db.add(PmWorkItem(code='WK-人工价', name_cn='人工改价行', unit='米', in_price=None))
                await db.flush()
                quote = await _make_quote(db)

                lines = await match_lines(
                    db,
                    [line(name='人工改价行', unit='米', unit_price='80', item_type='WORK')],
                )
                assert lines[0].labor_match_state == PmMatchState.price_update.value

                await quote_service.confirm_quote(
                    db,
                    quote.id,
                    lines=lines,
                    currency='RMB',
                    confirmed_by='测试员',
                    operator_id=None,
                    operator_name='测试员',
                )

                work_item = (await db.scalars(select(PmWorkItem).where(PmWorkItem.code == 'WK-人工价'))).one()
                assert work_item.in_price == Decimal('80.0000'), '人工报入价写进 work_item.in_price'

                history = list((await db.scalars(select(PmPriceHistory))).all())
                assert len(history) == 1
                assert history[0].work_item_id == work_item.id, '人工历史记 work_item_id'
                assert history[0].material_id is None
                assert history[0].field == 'in_price'
                assert history[0].new_value == Decimal('80.0000')
        finally:
            await engine.dispose()

    asyncio.run(_run())
