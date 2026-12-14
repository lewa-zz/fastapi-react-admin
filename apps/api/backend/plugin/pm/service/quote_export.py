"""报价单出件 —— 生成 xlsx：一个文件、两个 sheet（Materials / Works），VO 报价明细式。

版式（方案 §5）：深蓝表头白字，各 sheet 带小计，末尾总计。金额原样写（Decimal 转
字符串，不经过 float —— `Numeric(14,4)` 上的差一分钱是真金白银）。

这里**只生成文件**，不落库、不发信（M4 不碰邮件）。生成是 openpyxl 的正常用途
（excel_ops 那套「不要裸读」的坑是**解析**上传文件时的事，出件不涉及）。
"""

from __future__ import annotations

import io

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

if TYPE_CHECKING:
    from backend.plugin.pm.model import PmQuote, PmQuoteItem

#: VO 报价明细式的深蓝表头
_HEADER_FILL = PatternFill('solid', fgColor='1F4E79')
_HEADER_FONT = Font(color='FFFFFF', bold=True)
_SUBTOTAL_FILL = PatternFill('solid', fgColor='D9E2F3')
_THIN = Side(style='thin', color='BFBFBF')
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

#: 两个 sheet 共用的列定义：(表头, 取值函数)。金额 / 数量列右对齐。
#: M5.2 起「综合单价」拆成「材料单价 + 人工单价 + 综合单价」三列（综合价 = 材料 + 人工，后端算）。
_COLUMNS = (
    ('序号', lambda it: it.line_no),
    ('名称', lambda it: it.name_snapshot),
    ('规格要求', lambda it: it.spec_snapshot),
    ('品牌', lambda it: it.brand_snapshot),
    ('单位', lambda it: it.unit),
    ('数量', lambda it: _fmt_number(it.qty)),
    ('材料单价', lambda it: _fmt_number(it.material_unit_price)),
    ('人工单价', lambda it: _fmt_number(it.labor_unit_price)),
    ('综合单价', lambda it: _fmt_number(it.unit_price)),
    ('合计', lambda it: _fmt_number(it.amount)),
)


def _fmt_number(value: Decimal | None) -> str | None:
    """金额 / 数量写字符串，避免 openpyxl 把 Decimal 当浮点丢精度。"""
    if value is None:
        return None
    return format(value, 'f')


def _write_header(ws: Any, currency: str) -> None:
    """写深蓝表头（白字），单价 / 合计列带上币种。"""
    for idx, (header, _) in enumerate(_COLUMNS, start=1):
        text = header
        if header in ('材料单价', '人工单价', '综合单价', '合计') and currency and currency != 'RMB':
            text = f'{header}（{currency}）'
        cell = ws.cell(row=1, column=idx, value=text)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = _BORDER
    ws.row_dimensions[1].height = 22


def _write_rows(ws: Any, items: list[PmQuoteItem]) -> int:
    """写数据行，返回下一行的行号（表头占第 1 行，数据从第 2 行起）。"""
    for row_idx, item in enumerate(items, start=2):
        for col_idx, (_, getter) in enumerate(_COLUMNS, start=1):
            value = getter(item)
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = _BORDER
            if _COLUMNS[col_idx - 1][0] in ('数量', '材料单价', '人工单价', '综合单价', '合计'):
                cell.alignment = Alignment(horizontal='right')
            else:
                cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
    # 数据占第 2..N+1 行，下一行是 N+2（小计 / 总计不能压住最后一行数据）
    return 2 + len(items)


def _write_subtotal(ws: Any, row: int, label: str, amount: Decimal, currency: str, n_cols: int) -> None:
    """写一行小计 / 总计：金额落在「合计」列（最后一列），其余合并。"""
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=n_cols - 1)
    label_cell = ws.cell(row=row, column=1, value=label)
    label_cell.font = Font(bold=True)
    label_cell.alignment = Alignment(horizontal='right', vertical='center')
    label_cell.fill = _SUBTOTAL_FILL
    amount_cell = ws.cell(row=row, column=n_cols, value=_fmt_number(amount))
    amount_cell.font = Font(bold=True)
    amount_cell.fill = _SUBTOTAL_FILL
    amount_cell.alignment = Alignment(horizontal='right', vertical='center')
    for col in range(1, n_cols + 1):
        ws.cell(row=row, column=col).border = _BORDER


def _sheet_amount(items: list[PmQuoteItem]) -> Decimal:
    return sum((it.amount or Decimal(0) for it in items), start=Decimal(0))


def build_quote_xlsx(quote: PmQuote, items: list[PmQuoteItem]) -> bytes:
    """生成报价单 xlsx 字节：Materials / Works 两个 sheet，各带小计，末尾总计。"""
    wb = Workbook()
    n_cols = len(_COLUMNS)

    materials = [it for it in items if it.item_type == 'MATERIAL']
    works = [it for it in items if it.item_type == 'WORK']
    currency = quote.currency or 'RMB'

    # Materials sheet
    ws_m = wb.active
    ws_m.title = 'Materials'
    _write_header(ws_m, currency)
    next_row = _write_rows(ws_m, materials)
    _write_subtotal(ws_m, next_row, '材料小计', _sheet_amount(materials), currency, n_cols)

    # Works sheet
    ws_w = wb.create_sheet('Works')
    _write_header(ws_w, currency)
    next_row = _write_rows(ws_w, works)
    _write_subtotal(ws_w, next_row, '工作量小计', _sheet_amount(works), currency, n_cols)
    _write_subtotal(
        ws_w,
        next_row + 1,
        '总计',
        _sheet_amount(materials) + _sheet_amount(works),
        currency,
        n_cols,
    )

    for ws in (ws_m, ws_w):
        widths = (6, 30, 40, 14, 8, 10, 14, 14, 14, 14)
        for idx, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
