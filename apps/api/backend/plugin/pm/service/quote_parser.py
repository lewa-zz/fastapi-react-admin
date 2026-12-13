"""报入报价单的解析层 —— 把上传的 xlsx / pdf 变成规整的「行」。

这一层**只管「读得对不对」，零副作用**：不写库、不匹配材料、不改任何主数据。它保证
每一行要么是能读的字段、要么是一条显式的 warning（而不是一个看起来正常的空值 / 错值）。

两段结构（方案 §4 附录 D）：

- **分节行切段**：真实单据里「材料段 / 工作量段」就是分节行（如「一、材料费 Material」），
  分节行之下的数据行直接落 `item_type`（MATERIAL | WORK），不让用户手工选段。
- **币种**：表头「综合单价（USD）」→ 从表头识别币种落 `pm_quote.currency`；表头无币种
  标注时默认 RMB。一期不做汇率换算，只记原币种金额。
- **列匹配**：列集合不固定（10 列 / 16 列都见过）、表头带换行（「综合单价\\n（USD）」），
  一律按表头名匹配（不按列序号），匹配前归一化（去换行、去空格、全角括号转半角）。

🔴 **兜底规则（分节行缺失的单据）**：不猜段。`item_type` 置空 + 该行标「待确认」——这是
自动切段失败才退回手工的明确例外，不是默认猜。判定办法：一个「材料小计 / 工作量小计」会把
当前段收掉（`current_section = None`），之后的数据行若没遇到新的分节行，`item_type` 就是空。

🔴 **解析不出来就明确报错（进待确认），不许猜着填。** 金额 / 数量读不懂、行形状对不上时，
宁可该字段留空 + 记 warning，也不产出一个「看着对、数字错」的结果。
"""

from __future__ import annotations

import io
import re

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from backend.utils.excel_ops import read_sheet_rows

#: 表头里的关键列（key → 归一化后的别名集合）。比对前统一 `_norm`，所以不用登记大小写 /
#: 全角 / 换行变体 —— 那份归一化会先处理掉。
_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    'line_no': ('序号', '编号', 'no', 'no.', 'item'),
    'name': ('名称', '品名', '项目名称', '名称及规格', 'description', 'name'),
    'spec': ('规格要求', '规格', '规格型号', '技术要求', 'spec', 'specification'),
    'brand': ('品牌', 'brand', 'make'),
    'unit': ('单位', 'unit'),
    'qty': ('数量', 'qty', 'quantity', 'qty(pcs)'),
    'unit_price': ('综合单价', '单价', 'unitprice', 'price', 'unitprice(usd)', 'unitprice(rmb)'),
    'material_unit_price': ('材料单价', '材料费', '材料价'),
    'labor_unit_price': ('人工单价', '人工费', '人工价'),
    'amount': ('合计', '合价', '金额', '总价', 'amount', 'subtotal'),
    'remark': ('备注', 'remarks', 'remark', 'note'),
    'delivery': ('交货周期', '交货期', '货期', '交付周期', 'delivery', 'leadtime'),
}

#: 币种识别的关键词（`_detect_currency` 用）。USD 显式认；RMB 是默认，显式标注只是确认。
_USD_MARKERS = ('usd', '$', '美元', 'usdollar')
_RMB_MARKERS = ('rmb', '￥', '元', '人民币', 'cny')

#: 分节 / 小计 / 合计 / 备注行识别的关键词。**小计 / 合计要在分节之前判** ——
#: 「材料小计 Material Subtotal」同时含「材料」和「小计」，先判小计才不会把它当分节行。
_SUBTOTAL_MARKERS = ('小计', 'subtotal', 'sub-total')
_TOTAL_MARKERS = ('合计', 'total', '总计', 'grandtotal')
_MATERIAL_MARKERS = ('材料', 'material')
_WORK_MARKERS = ('施工', '安装', '调试', '人工', '劳务', 'labour', 'labor', 'construction', 'installation', 'work')

#: PDF 数据行里「尾部数字串」的匹配：名称（可能带空格）后面跟着 2~3 个数字。
#: 只是**尽力而为**的兜底 —— pypdf 拿不到单元格边界，PDF 的数字列大概率要靠人工核对。
_PDF_LINE_RE = re.compile(
    r'^(?P<line_no>\d+)?\s*(?P<name>.*?)\s+(?P<num>[\d,]+(?:\.\d+)?(?:\s+[\d,]+(?:\.\d+)?){1,2})$'
)


def _norm(text: str) -> str:
    """归一化：去换行 / 空格 / 制表，全角括号转半角，统一小写。

    列匹配、分节行识别、币种识别都走这一份 —— 表头「综合单价\\n（USD）」和
    「综合单价(usd)」在这里是同一个东西。
    """
    t = text.replace('\u3000', ' ').replace('\xa0', ' ')
    t = t.replace('（', '(').replace('）', ')')
    t = t.replace('，', ',').replace('：', ':')
    t = ''.join(t.split())
    return t.lower()


def _header_key(text: str) -> str:
    """表头匹配专用：`_norm` 之后再剥掉表尾带币种的括号。

    表头「综合单价（USD）」归一化后是「综合单价(usd)」，剥掉括号就是「综合单价」——
    币种识别由 `_detect_currency` 单独做，列匹配不该被币种后缀绊住。
    """
    t = _norm(text)
    return re.sub(r'\([^)]*\)$', '', t).strip()


@dataclass
class ParsedLine:
    """解析出的一行（还没匹配材料、没落库）。"""

    line_no: int | None  #: 源文档的序号（1 起，可空）
    row_no: int  #: 源文档的行号（Excel 行号 1 起；PDF 是行序 1 起）
    item_type: str | None  #: MATERIAL / WORK / None（待确认）
    name: str | None
    spec: str | None
    brand: str | None
    unit: str | None
    qty: Decimal | None
    unit_price: Decimal | None
    amount: Decimal | None
    remark: str | None
    delivery: str | None
    material_unit_price: Decimal | None = None  #: 材料单价（M5.2 两列价；旧格式材料节填综合价、人工节填 0）
    labor_unit_price: Decimal | None = None  #: 人工单价（旧格式人工节填综合价、材料节填 0）


@dataclass
class ParsedQuote:
    """一次解析的完整结果。零副作用 —— 只有这一份内存结构。"""

    lines: list[ParsedLine] = field(default_factory=list)
    currency: str = 'RMB'
    warnings: list[str] = field(default_factory=list)
    skipped_rows: int = 0  #: 小计 / 合计 / 备注 / 空行 —— 跳过但对账用
    title: str | None = None


def _to_decimal(text: str | None) -> Decimal | None:
    """把单元格文本转 Decimal。读不懂返回 None（由调用方记 warning），不抛。

    千分位逗号 / 全角逗号先剥掉 —— 文本格里常见（数字格不会走到这里，excel_ops
    已经把它归一成 '1015.625' 这种）。
    """
    if text is None:
        return None
    t = str(text).replace(',', '').replace('，', '').strip()
    if not t:
        return None
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def _compute_amount(qty: Decimal | None, unit_price: Decimal | None) -> Decimal | None:
    """金额 = 数量 × 单价（后端算，方案 §2.5「amount 后端算，前端传了也覆盖」）。

    源表里的「合计」列常常是 `=数量*单价` 的公式（excel_ops 按 data_only=False 会拒掉公式、
    归一成 None），所以金额**一律**由这里算，不读源表那一列 —— 这也保证合并时的「Σ金额」
    和逐行金额是同一个口径（都是 数量 × 单价）。
    """
    if qty is None or unit_price is None:
        return None
    return (qty * unit_price).quantize(Decimal('0.0001'))


def _sum_unit_price(material: Decimal | None, labor: Decimal | None) -> Decimal | None:
    """综合单价 = 材料单价 + 人工单价（两列都空返回 None，单列空按 0 算）。"""
    if material is None and labor is None:
        return None
    return (material or Decimal(0)) + (labor or Decimal(0))


def _classify_first_cell(cell: str | None) -> str:
    """按「第一个非空格子」给行归类：data / material / work / subtotal / remark / blank。

    数据行的序号（纯数字）在第一列，分节行 / 小计 / 合计 / 备注行的标记文本也在第一列 ——
    所以看第一格就够了。`material` / `work` 表示「这是一条分节行」，其余都是「非数据行」。
    """
    if cell is None or not cell.strip():
        return 'blank'
    raw = cell.strip()
    # 纯数字 = 数据行的序号
    if re.fullmatch(r'\d+', raw):
        return 'data'
    t = _norm(raw)
    if t.startswith('备注'):
        return 'remark'
    if any(k in t for k in _SUBTOTAL_MARKERS):
        return 'subtotal'
    if any(k in t for k in _TOTAL_MARKERS):
        return 'total'
    if any(k in t for k in _MATERIAL_MARKERS):
        return 'material'
    if any(k in t for k in _WORK_MARKERS):
        return 'work'
    return 'data'


def _map_headers(header_row: list[str | None]) -> dict[str, int]:
    """把表头行映射成 `列 key → 下标`。归一化后按别名认列，不按位置。

    找不到的列下标为 -1（取值时转 None）。表头里有「综合单价\\n（USD）」这种脏写法，
    `_norm` 已经把它规整成 `综合单价(usd)`，别名里登记 `综合单价` 就能认到。
    """
    lookup: dict[str, str] = {}
    for key, aliases in _HEADER_ALIASES.items():
        for alias in aliases:
            lookup[_header_key(alias)] = key

    index: dict[str, int] = {}
    for idx, cell in enumerate(header_row):
        if cell is None:
            continue
        key = lookup.get(_header_key(cell))
        if key is not None and key not in index:
            index[key] = idx
    return index


def _detect_currency(header_row: list[str | None]) -> str:
    """从表头识别币种：有 USD / $ / 美元 → USD，否则 RMB（默认）。"""
    joined = _norm(' '.join(c for c in header_row if c))
    if any(k in joined for k in _USD_MARKERS):
        return 'USD'
    return 'RMB'


def _cell(row: list[str | None], idx: int) -> str | None:
    if idx < 0 or idx >= len(row):
        return None
    return row[idx]


def _parse_header_cell(cell: str | None) -> int | None:
    """数据行的「序号」列：纯数字 → int，否则 None。"""
    if cell is None:
        return None
    raw = cell.strip()
    if re.fullmatch(r'\d+', raw):
        return int(raw)
    return None


def _emit_data_row(
    quote: ParsedQuote,
    row: list[str | None],
    row_no: int,
    current_section: str | None,
    header_map: dict[str, int],
    *,
    two_price_format: bool,
) -> None:
    """把一行数据格转成 `ParsedLine` 追加进 `quote.lines`（读不懂的地方记 warning，不静默留空）。

    `two_price_format`：表头同时有「材料单价」+「人工单价」→ 一行两价（新格式）；
    否则走旧格式（分节 + 单一综合单价），材料节单价进材料列人工列 0、人工节反之。
    """
    name = _cell(row, header_map.get('name', -1))
    if not name:
        # 没有名称的行不能算数据行（要么是空行、要么是读不懂的行）—— 记 warning 跳过，
        # 不产出一个「看着有、实际空」的行
        quote.warnings.append(f'第 {row_no} 行没有「名称」，已跳过')
        quote.skipped_rows += 1
        return

    qty = _to_decimal(_cell(row, header_map.get('qty', -1)))
    if two_price_format:
        material_unit_price = _to_decimal(_cell(row, header_map.get('material_unit_price', -1)))
        labor_unit_price = _to_decimal(_cell(row, header_map.get('labor_unit_price', -1)))
        unit_price = _sum_unit_price(material_unit_price, labor_unit_price)
    else:
        unit_price = _to_decimal(_cell(row, header_map.get('unit_price', -1)))
        # 旧格式（分节 + 单一综合单价）：材料节 → 材料列有值人工列 0；人工节反之
        if current_section == 'MATERIAL':
            material_unit_price = unit_price
            labor_unit_price = Decimal(0)
        elif current_section == 'WORK':
            material_unit_price = Decimal(0)
            labor_unit_price = unit_price
        else:
            material_unit_price = None
            labor_unit_price = None

    line = ParsedLine(
        line_no=_parse_header_cell(_cell(row, header_map.get('line_no', -1))),
        row_no=row_no,
        item_type=current_section,
        name=name,
        spec=_cell(row, header_map.get('spec', -1)),
        brand=_cell(row, header_map.get('brand', -1)),
        unit=_cell(row, header_map.get('unit', -1)),
        qty=qty,
        unit_price=unit_price,
        amount=_compute_amount(qty, unit_price),
        remark=_cell(row, header_map.get('remark', -1)),
        delivery=_cell(row, header_map.get('delivery', -1)),
        material_unit_price=material_unit_price,
        labor_unit_price=labor_unit_price,
    )
    # 数字读不懂的地方显式记 warning，不静默留空
    for key, label in (
        ('qty', '数量'),
        ('material_unit_price', '材料单价'),
        ('labor_unit_price', '人工单价'),
        ('unit_price', '综合单价'),
    ):
        if getattr(line, key) is None and _cell(row, header_map.get(key, -1)):
            quote.warnings.append(f'第 {row_no} 行「{label}」读不懂（原值 {_cell(row, header_map.get(key, -1))!r}）')
    quote.lines.append(line)


def _find_header(rows: list[list[str | None]]) -> tuple[int, dict[str, int]]:
    """找表头行：第一个含「名称」列的行。找不到返回 (-1, {})。"""
    for i, row in enumerate(rows):
        candidate = _map_headers(row)
        if 'name' in candidate:
            return i, candidate
    return -1, {}


def _find_title(rows: list[list[str | None]], header_idx: int) -> str | None:
    """表头之前第一行非空 = 标题行（如果有）。"""
    for row in rows[:header_idx]:
        first = next((c for c in row if c), None)
        if first:
            return first
    return None


def parse_xlsx(raw: bytes) -> ParsedQuote:
    """解析 xlsx（经 `excel_ops.read_sheet_rows`，不自己裸读 openpyxl）。

    流程：读行 → 找表头（第一个含「名称」的行）→ 认币种 → 逐行按分节行 / 小计 / 数据
    归类。数据行按当前分节落 `item_type`；分节被小计收掉后、又没有新分节行时，`item_type`
    为空（待确认，不猜段）。
    """
    rows = read_sheet_rows(raw)
    quote = ParsedQuote()

    header_idx, header_map = _find_header(rows)
    if header_idx < 0:
        quote.warnings.append('找不到表头（没有「名称」列），整份文件无法解析')
        return quote

    quote.currency = _detect_currency(rows[header_idx])
    if quote.currency != 'RMB':
        quote.warnings.append(f'币种识别为 {quote.currency}（一期不换算，原币种金额直接落库）')
    quote.title = _find_title(rows, header_idx)

    # 表头同时出现「材料单价」+「人工单价」→ 新格式（一行两价）；只有「综合单价」→ 旧格式（分节）
    two_price_format = 'material_unit_price' in header_map and 'labor_unit_price' in header_map

    current_section: str | None = None
    for row_no, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        kind = _classify_first_cell(next((c for c in row if c), None))
        if kind in ('blank', 'remark', 'total'):
            quote.skipped_rows += 1
        elif kind == 'subtotal':
            quote.skipped_rows += 1
            # 小计收掉当前段：之后的数据行若没有新分节行，item_type 为空（待确认）
            current_section = None
        elif kind == 'material':
            current_section = 'MATERIAL'
        elif kind == 'work':
            current_section = 'WORK'
        else:
            _emit_data_row(quote, row, row_no, current_section, header_map, two_price_format=two_price_format)

    if not quote.lines:
        quote.warnings.append('没有解析出任何数据行（可能表头识别错了）')
    return quote


def parse_pdf(raw: bytes) -> ParsedQuote:
    """解析 pdf（经 pypdf 文本层）。

    pypdf 只给文本、不给单元格边界，所以数字列的抽取是**尽力而为**：数据行按
    「名称 + 尾部 2~3 个数字」的启发式拆，拆不出来就把整行当名称、数字留空，
    并记 warning 让用户手工核对。分节 / 小计 / 合计 / 币种的识别和 xlsx 同一套关键词。
    """
    from pypdf import PdfReader

    quote = ParsedQuote()
    try:
        reader = PdfReader(io.BytesIO(raw))
        text = '\n'.join(page.extract_text() or '' for page in reader.pages)
    except Exception as exc:
        quote.warnings.append(f'PDF 读不出来（{type(exc).__name__}），请换 xlsx 或手工录入')
        return quote

    quote.currency = 'USD' if any(k in _norm(text) for k in _USD_MARKERS) else 'RMB'

    current_section: str | None = None
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line_text = raw_line.strip()
        if not line_text:
            quote.skipped_rows += 1
            continue
        kind = _classify_first_cell(line_text)
        if kind in ('blank', 'remark', 'total'):
            quote.skipped_rows += 1
            continue
        if kind == 'subtotal':
            quote.skipped_rows += 1
            current_section = None
            continue
        if kind == 'material':
            current_section = 'MATERIAL'
            continue
        if kind == 'work':
            current_section = 'WORK'
            continue

        m = _PDF_LINE_RE.match(line_text)
        if not m:
            # 拆不出数字列：整行当名称，数字留空，明确提示（不猜）
            quote.lines.append(
                ParsedLine(
                    line_no=None,
                    row_no=line_no,
                    item_type=current_section,
                    name=line_text,
                    spec=None,
                    brand=None,
                    unit=None,
                    qty=None,
                    unit_price=None,
                    amount=None,
                    remark=None,
                    delivery=None,
                )
            )
            quote.warnings.append(f'PDF 第 {line_no} 行拆不出数字列，请手工核对')
            continue

        nums = [_to_decimal(x) for x in m.group('num').split()]
        nums = [x for x in nums if x is not None]
        amount = nums[-1] if nums else None
        unit_price = nums[-2] if len(nums) >= 2 else None
        qty = nums[-3] if len(nums) >= 3 else None
        quote.lines.append(
            ParsedLine(
                line_no=_parse_header_cell(m.group('line_no')),
                row_no=line_no,
                item_type=current_section,
                name=m.group('name').strip() or None,
                spec=None,
                brand=None,
                unit=None,
                qty=qty,
                unit_price=unit_price,
                amount=amount,
                remark=None,
                delivery=None,
            )
        )

    if not quote.lines:
        quote.warnings.append('没有解析出任何数据行（PDF 文本层可能没有可读的表格）')
    return quote


def parse_quote_bytes(raw: bytes, filename: str) -> ParsedQuote:
    """按扩展名分发。只认 xlsx / pdf，其余在调用方（`read_table_upload` 只认 xlsx）之前拦。"""
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext == 'xlsx':
        return parse_xlsx(raw)
    if ext == 'pdf':
        return parse_pdf(raw)
    raise ValueError(f'不支持的报价单文件类型：.{ext}（只支持 xlsx / pdf）')
