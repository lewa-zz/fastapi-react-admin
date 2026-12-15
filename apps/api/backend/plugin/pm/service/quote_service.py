"""报入报价单服务：匹配 / 合并 / 确认落库 / 出件。

关键口径（方案 §4 / §5）：

- **四态匹配**：逐行按 `code → name_cn 精确 → name_cn 归一化 → 规格辅助` 三级找材料，
  三级都不中才 `NO_MATERIAL`，**不模糊猜**。匹配结果落在 `match_state`（标红状态进库）。
- **不确认不写库**：`match_lines` 只读材料表、零副作用；真正写库只有 `confirm_quote`。
- **同材料多行合并**：唯一键 `(quote_id, item_type, material_id, …)`，同料多行数量相加、
  单价取加权均价（Σ金额 ÷ Σ数量，4 位）；数量合计为 0/缺失取最高单价；`merge_note` 记原各行单价。
- **确认后才写材料价**：`PRICE_UPDATE`（原价 0/空）直接写；`PRICE_CONFLICT`（原价≠新价）
  默认保持原价，用户点了才改（`price_changed=True` 才写）—— 写材料价走 M2 的
  `price_service.apply_price_change`，`source_type=QUOTE`、`source_no=单号`。
- **行快照**：确认时把材料的 `code` / `name_cn` / `unit` / `in_price` 复制进行的快照列，
  之后主数据改名 / 改价不影响历史单据（T9）。

事务归属：本服务**不提交**，`db` 是调用方的会话（同 `si_service` / `material_service`）。
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, TypeVar

from sqlalchemy import select

from backend.app.admin.service.file_service import file_service
from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import paging_data
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.model.price_history import PmPriceHistory
from backend.plugin.materials.service.price_service import IN_PRICE, price_service
from backend.plugin.pm.crud.crud_quote import pm_quote_dao, pm_quote_item_dao
from backend.plugin.pm.enums import PmMatchState, PmQuoteDirection, PmQuoteItemType, PmQuoteStatus
from backend.plugin.pm.model import PmParty, PmQuote, PmQuoteFile, PmQuoteItem, PmSi, PmWorkItem
from backend.plugin.pm.schema.quote import GetPmQuoteDetail, GetPmQuoteFileDetail
from backend.plugin.pm.service.quote_parser import ParsedLine, _compute_amount, _norm, _sum_unit_price
from backend.utils.timezone import timezone

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from fastapi import UploadFile
    from sqlalchemy.ext.asyncio import AsyncSession

    from backend.plugin.pm.schema.quote import AddPmQuoteItemParam, UpdatePmQuoteItemParam, UpdatePmQuoteParam

#: 项目代号 —— 编号格式写死 `BKK03-<DC>[-FITOUT]-DRT-QIN/QTN-<NNN>`（与 M1 同一口径）
PROJECT_CODE = 'BKK03'


@dataclass
class QuoteLine:
    """报价行（解析结果 + 匹配结果 + 用户确认后的最终值）。"""

    line_no: int | None
    row_no: int
    item_type: str | None
    name: str | None
    spec: str | None
    brand: str | None
    unit: str | None
    qty: Decimal | None
    unit_price: Decimal | None
    amount: Decimal | None
    remark: str | None
    delivery: str | None
    # 匹配结果
    material_id: int | None = None
    work_item_id: int | None = None
    match_state: str | None = None
    price_changed: bool = False
    merge_note: str | None = None
    #: 匹配到的材料当前报入价（预览里给「原价 vs 新价」用；不落库）
    material_in_price: Decimal | None = None
    # M5.2 两列价
    material_unit_price: Decimal | None = None
    labor_unit_price: Decimal | None = None
    labor_match_state: str | None = None
    #: 匹配到的工作量当前报入价（预览用；不落库）
    labor_in_price: Decimal | None = None


def from_parsed(line: ParsedLine) -> QuoteLine:
    """解析行 → 报价行（匹配结果默认空）。"""
    return QuoteLine(
        line_no=line.line_no,
        row_no=line.row_no,
        item_type=line.item_type,
        name=line.name,
        spec=line.spec,
        brand=line.brand,
        unit=line.unit,
        qty=line.qty,
        unit_price=line.unit_price,
        amount=line.amount,
        remark=line.remark,
        delivery=line.delivery,
        material_unit_price=line.material_unit_price,
        labor_unit_price=line.labor_unit_price,
    )


_T = TypeVar('_T')


def _first_matching(items: list[_T], predicate: Callable[[_T], bool]) -> _T | None:
    """返回第一个满足谓词的项。"""
    return next((x for x in items if predicate(x)), None)


def _match_material(materials: list[PmMaterial], line: QuoteLine) -> PmMaterial | None:
    """三级匹配：code → name_cn 精确 → name_cn 归一化 → 规格辅助。不模糊猜。"""
    name = (line.name or '').strip()
    norm_name = _norm(name) if name else ''
    spec = _norm(line.spec) if line.spec else ''

    # 每个 tier 一个「给定材料是否命中」的判据；按顺序找，命中即返回
    predicates: list[Callable[[PmMaterial], bool]] = []
    if name:
        predicates.extend((lambda m: bool(m.code and m.code == name), lambda m: m.name_cn == name))
    if norm_name:
        predicates.append(lambda m: _norm(m.name_cn) == norm_name)
    if spec:
        predicates.append(lambda m: bool(m.spec and _norm(m.spec) == spec))

    for predicate in predicates:
        found = _first_matching(materials, predicate)
        if found is not None:
            return found
    return None


def _match_work_item(work_items: list[PmWorkItem], line: QuoteLine) -> PmWorkItem | None:
    """人工匹配：工序名（name_cn）精确 → 归一化 → 专业（discipline）辅助。与材料三级匹配同构，不模糊猜。"""
    name = (line.name or '').strip()
    norm_name = _norm(name) if name else ''
    spec = _norm(line.spec) if line.spec else ''

    predicates: list[Callable[[PmWorkItem], bool]] = []
    if name:
        predicates.append(lambda w: w.name_cn == name)
    if norm_name:
        predicates.append(lambda w: _norm(w.name_cn) == norm_name)
    if spec:
        predicates.append(lambda w: bool(w.discipline and _norm(w.discipline) == spec))

    for predicate in predicates:
        found = _first_matching(work_items, predicate)
        if found is not None:
            return found
    return None


def _compute_match_state(
    material: PmMaterial | PmWorkItem | None, line: QuoteLine, *, unit_price: Decimal | None
) -> str | None:
    """匹配状态（材料 / 人工共用）。

    主数据找不到 → NO_MATERIAL；主数据单位与单据行单位不一致 → UNIT_MISMATCH（金额留空）；
    否则按价格关系判。价格没读到（unit_price 为 None）只判「是否找得到」，不判价格 ——
    找不到价格就没法说冲突 / 更新，返回 MATCHED（认得主数据、价另说）。
    """
    if material is None:
        return PmMatchState.no_material.value
    # 两边单位都有值且不同 → UNIT_MISMATCH，不许走 PRICE_CONFLICT、不许直接乘出金额
    if material.unit and line.unit and material.unit != line.unit:
        return PmMatchState.unit_mismatch.value
    new_price = unit_price
    if new_price is None:
        return PmMatchState.matched.value
    old_price = material.in_price
    if old_price is None or old_price == 0:
        return PmMatchState.price_update.value
    if old_price == new_price:
        return PmMatchState.matched.value
    return PmMatchState.price_conflict.value


async def match_lines(db: AsyncSession, lines: list[QuoteLine]) -> list[QuoteLine]:
    """逐行算 `match_state` / `labor_match_state`（**零副作用**：只读主数据表，不写库）。

    按两列价各自是否有值分开匹配（与 `item_type` 解耦）：材料列有非 0 值 → 匹配材料，
    人工列有非 0 值 → 匹配人工，两者互不影响 —— 新格式一行两价可以「材料 MATCHED +
    人工 NO_MATERIAL」。单位不一致 → UNIT_MISMATCH 且金额留空。
    """
    if not lines:
        return []
    materials = list(
        (await db.scalars(select(PmMaterial).where(PmMaterial.deleted == 0, PmMaterial.active.is_(True)))).all()
    )
    work_items = list(
        (await db.scalars(select(PmWorkItem).where(PmWorkItem.deleted == 0, PmWorkItem.active.is_(True)))).all()
    )
    out: list[QuoteLine] = []
    for line in lines:
        # 材料侧：有非 0 材料价才匹配（0 = 免费 / 旧格式人工节的占位，不匹配主数据）
        if line.material_unit_price is not None and line.material_unit_price != 0:
            material = _match_material(materials, line)
            line.material_id = material.id if material else None
            line.material_in_price = material.in_price if material else None
            line.match_state = _compute_match_state(material, line, unit_price=line.material_unit_price)
        else:
            line.material_id = None
            line.match_state = None

        # 人工侧：有非 0 人工价才匹配
        if line.labor_unit_price is not None and line.labor_unit_price != 0:
            work_item = _match_work_item(work_items, line)
            line.work_item_id = work_item.id if work_item else None
            line.labor_in_price = work_item.in_price if work_item else None
            line.labor_match_state = _compute_match_state(work_item, line, unit_price=line.labor_unit_price)
        else:
            line.work_item_id = None
            line.labor_match_state = None

        # 单位不一致 → 金额留空（不许直接乘出金额，进待确认）
        if line.match_state == PmMatchState.unit_mismatch.value or (
            line.labor_match_state == PmMatchState.unit_mismatch.value
        ):
            line.amount = None
        out.append(line)
    return out


def merge_lines(lines: list[QuoteLine]) -> list[QuoteLine]:
    """同材料多行合并成一行（纯函数，T10 直接测）。

    合并键 = `material_id`（仅 `item_type=MATERIAL` 且 `material_id` 非空才合并）；
    WORK / 待确认 / NO_MATERIAL 行不合并，逐行保留。

    合并口径：数量相加；单价 = Σ金额 ÷ Σ数量（4 位）；数量合计为 0/缺失取最高单价；
    `merge_note` 记原各行单价。合并后的 `amount` 重算 = 数量 × 加权均价。
    """
    groups: dict[tuple[str, int], list[QuoteLine]] = {}
    order: list[tuple[str, int] | int] = []  # 记录出现顺序（组 key 或行 id）
    for idx, line in enumerate(lines):
        if line.item_type == 'MATERIAL' and line.material_id is not None:
            key = ('MATERIAL', line.material_id)
            groups.setdefault(key, []).append(line)
            if key not in order:
                order.append(key)
        else:
            order.append(idx)

    result: list[QuoteLine] = []
    for entry in order:
        if isinstance(entry, tuple):
            group = groups[entry]
            if len(group) == 1:
                result.append(group[0])
                continue
            result.append(_merge_group(group))
        else:
            result.append(lines[entry])
    return result


def _weighted_price(group: list[QuoteLine], attr: str) -> Decimal | None:
    """按数量加权平均某个单价列（合并时两列价各自重算）。"""
    qty_total = sum((ln.qty or Decimal(0) for ln in group), start=Decimal(0))
    amount_total = sum(((getattr(ln, attr) or Decimal(0)) * (ln.qty or Decimal(0)) for ln in group), start=Decimal(0))
    if qty_total > 0:
        return (amount_total / qty_total).quantize(Decimal('0.0001'))
    prices = [getattr(ln, attr) for ln in group if getattr(ln, attr) is not None]
    return max(prices) if prices else None


def _merge_group(group: list[QuoteLine]) -> QuoteLine:
    """把同一材料的若干行合并成一行。"""
    first = group[0]
    qty_total = sum((ln.qty or Decimal(0) for ln in group), start=Decimal(0))
    amount_total = sum((ln.amount or Decimal(0) for ln in group), start=Decimal(0))
    if qty_total > 0:
        unit_price = (amount_total / qty_total).quantize(Decimal('0.0001'))
    else:
        # 数量合计为 0/缺失 → 取最高单价（不低报）
        prices = [ln.unit_price for ln in group if ln.unit_price is not None]
        unit_price = max(prices) if prices else None

    prices = ' / '.join(str(ln.unit_price) for ln in group if ln.unit_price is not None)
    merged = QuoteLine(
        line_no=first.line_no,
        row_no=first.row_no,
        item_type=first.item_type,
        name=first.name,
        spec=first.spec,
        brand=first.brand,
        unit=first.unit,
        qty=qty_total if qty_total > 0 else None,
        unit_price=unit_price,
        amount=_compute_amount(qty_total if qty_total > 0 else None, unit_price),
        remark=first.remark,
        delivery=first.delivery,
        material_id=first.material_id,
        work_item_id=first.work_item_id,
        match_state=first.match_state,
        price_changed=first.price_changed,
        merge_note=f'原 {len(group)} 行已合并（{prices}）',
        material_unit_price=_weighted_price(group, 'material_unit_price'),
        labor_unit_price=_weighted_price(group, 'labor_unit_price'),
        labor_match_state=first.labor_match_state,
        labor_in_price=first.labor_in_price,
    )
    return merged


def _resolve_line_prices(
    line: QuoteLine, material: PmMaterial | None, work_item: PmWorkItem | None
) -> tuple[Decimal | None, Decimal | None, Decimal | None, Decimal | None]:
    """两列价各自判 PRICE_CONFLICT 保持原价（方案 §4），算综合价 + 金额。

    返回 (material_price, labor_price, unit_price, amount)。单位不一致 → amount 留空。
    """
    material_price = line.material_unit_price
    if material is not None and line.match_state == PmMatchState.price_conflict.value and not line.price_changed:
        material_price = material.in_price
    labor_price = line.labor_unit_price
    if work_item is not None and line.labor_match_state == PmMatchState.price_conflict.value and not line.price_changed:
        labor_price = work_item.in_price

    unit_price = _sum_unit_price(material_price, labor_price)
    if line.match_state == PmMatchState.unit_mismatch.value or (
        line.labor_match_state == PmMatchState.unit_mismatch.value
    ):
        amount = None
    elif line.amount is not None:
        amount = line.amount
    else:
        amount = _compute_amount(line.qty, unit_price)
    return material_price, labor_price, unit_price, amount


class QuoteService:
    """报入报价单服务类。"""

    # ── 查询 ──────────────────────────────────────────────────────────────────────

    @staticmethod
    async def _get(db: AsyncSession, pk: int) -> PmQuote:
        quote = await pm_quote_dao.get(db, pk)
        if not quote:
            raise errors.NotFoundError(msg=t('error.pm.quote_not_found', pk=pk))
        return quote

    async def get_quote(self, db: AsyncSession, pk: int) -> PmQuote:
        return await self._get(db, pk)

    async def get_quote_detail(self, db: AsyncSession, pk: int) -> GetPmQuoteDetail:
        """详情冗余返回：`si_id` → `pm_si.si_no`、`party_id` → `pm_party.name`（显式 select，不建 relationship）。"""
        quote = await self._get(db, pk)
        detail = GetPmQuoteDetail.model_validate(quote)
        if quote.si_id is not None:
            si_row = (
                await db.execute(select(PmSi.si_no, PmSi.title).where(PmSi.id == quote.si_id, PmSi.deleted == 0))
            ).first()
            if si_row is not None:
                detail.si_no = si_row.si_no
                detail.si_title = si_row.title
        if quote.party_id is not None:
            detail.party_name = await db.scalar(
                select(PmParty.name).where(PmParty.id == quote.party_id, PmParty.deleted == 0)
            )
        return detail

    async def list_items(self, db: AsyncSession, pk: int) -> list[PmQuoteItem]:
        await self._get(db, pk)
        return await pm_quote_item_dao.list_by_quote(db, pk)

    # ── 明细行 CRUD（报入 / 报出通用；SENT 后锁定）─────────────────────────────────

    @staticmethod
    def _ensure_items_editable(quote: PmQuote) -> None:
        """增删改明细行只拦 SENT（DRAFT / CONFIRMED 都放行）。"""
        if quote.status == PmQuoteStatus.sent.value:
            raise errors.RequestError(msg=t('error.pm.quote_sent_locked', quote_no=quote.quote_no))

    @staticmethod
    async def _recalc_items(db: AsyncSession, quote: PmQuote) -> None:
        """重排行号 1..N + 重算 `total_amount`（所有行 amount 之和）。"""
        items = await pm_quote_item_dao.list_by_quote(db, quote.id)
        total = Decimal(0)
        for idx, item in enumerate(items, start=1):
            item.line_no = idx
            total += item.amount or Decimal(0)
        quote.total_amount = total

    @staticmethod
    async def _resolve_source(
        db: AsyncSession, *, material_id: int | None, work_item_id: int | None
    ) -> tuple[PmMaterial | None, PmWorkItem | None]:
        """按 ID 加载主数据（软删视同不存在）。"""
        material: PmMaterial | None = None
        work_item: PmWorkItem | None = None
        if material_id is not None:
            material = await db.scalar(select(PmMaterial).where(PmMaterial.id == material_id, PmMaterial.deleted == 0))
            if material is None:
                raise errors.NotFoundError(msg=t('error.pm.material_not_found', pk=material_id))
        if work_item_id is not None:
            work_item = await db.scalar(
                select(PmWorkItem).where(PmWorkItem.id == work_item_id, PmWorkItem.deleted == 0)
            )
            if work_item is None:
                raise errors.NotFoundError(msg=t('error.pm.work_item_not_found', pk=work_item_id))
        return material, work_item

    async def add_item(self, db: AsyncSession, pk: int, *, obj: AddPmQuoteItemParam) -> PmQuoteItem:
        """新增一行：主数据带出快照，纯手动直接用 body；重算 line_no + total_amount。

        - 材料 / 工作量：`item_type` 强制 MATERIAL / WORK，`unit_price` 没传用主数据 in_price；
        - 纯手动：`item_type` 可空（待确认），`markup_rate` / `in_price_snapshot` 不自动算。
        """
        quote = await self._get(db, pk)
        self._ensure_items_editable(quote)

        material, work_item = await self._resolve_source(db, material_id=obj.material_id, work_item_id=obj.work_item_id)
        name = (obj.name or '').strip()
        if material is None and work_item is None and not name:
            raise errors.RequestError(msg=t('error.pm.quote_item_need_name_or_source'))

        if material is not None:
            item_type: str | None = PmQuoteItemType.material.value
            code_snapshot = material.code
            name_snapshot = material.name_cn
            spec_snapshot = material.spec
            brand_snapshot = material.brand
            unit = material.unit
            in_price_snapshot = material.in_price
            labor_in_price_snapshot = None
            material_unit_price = obj.material_unit_price if obj.material_unit_price is not None else material.in_price
            labor_unit_price = obj.labor_unit_price
        elif work_item is not None:
            item_type = PmQuoteItemType.work.value
            code_snapshot = work_item.code
            name_snapshot = work_item.name_cn
            spec_snapshot = None
            brand_snapshot = None
            unit = work_item.unit
            in_price_snapshot = None
            labor_in_price_snapshot = work_item.in_price
            material_unit_price = obj.material_unit_price
            labor_unit_price = obj.labor_unit_price if obj.labor_unit_price is not None else work_item.in_price
        else:
            item_type = obj.item_type
            code_snapshot = None
            name_snapshot = name
            spec_snapshot = obj.spec
            brand_snapshot = obj.brand
            unit = obj.unit
            in_price_snapshot = None
            labor_in_price_snapshot = None
            material_unit_price = obj.material_unit_price
            labor_unit_price = obj.labor_unit_price

        unit_price = _sum_unit_price(material_unit_price, labor_unit_price)

        existing = await pm_quote_item_dao.list_by_quote(db, quote.id)
        item = PmQuoteItem(
            quote_id=quote.id,
            line_no=len(existing) + 1,
            name_snapshot=name_snapshot,
            item_type=item_type,
            material_id=material.id if material else None,
            work_item_id=work_item.id if work_item else None,
            code_snapshot=code_snapshot,
            spec_snapshot=spec_snapshot,
            brand_snapshot=brand_snapshot,
            unit=unit,
            qty=obj.qty,
            material_unit_price=material_unit_price,
            labor_unit_price=labor_unit_price,
            unit_price=unit_price,
            amount=_compute_amount(obj.qty, unit_price),
            in_price_snapshot=in_price_snapshot,
            labor_in_price_snapshot=labor_in_price_snapshot,
        )
        db.add(item)
        await db.flush()
        await self._recalc_items(db, quote)
        return item

    async def _apply_price_change(
        self,
        db: AsyncSession,
        quote: PmQuote,
        item: PmQuoteItem,
        new_value: Decimal,
        old_value: Decimal | None,
        operator_id: int | None,
        operator_name: str | None,
        *,
        kind: str,
    ) -> None:
        """改行价写 `pm_price_history`（source_type=QUOTE、source_no=单号）。

        `kind` 区分改的是哪一列价：`material` → 材料历史（`material_id`）、
        `labor` → 人工历史（`work_item_id`）。纯手动行（无对应主数据）不写历史。
        """
        field = 'in_price' if quote.direction == PmQuoteDirection.in_.value else 'out_price'
        if kind == 'material' and item.material_id is not None:
            material = await db.scalar(select(PmMaterial).where(PmMaterial.id == item.material_id))
            if material is not None:
                await price_service.apply_price_change(
                    db,
                    material=material,
                    field=field,
                    new_value=new_value,
                    source_type='QUOTE',
                    source_no=quote.quote_no,
                    source_id=item.id,
                    operator_id=operator_id,
                    operator_name=operator_name,
                )
        elif kind == 'labor' and item.work_item_id is not None:
            db.add(
                PmPriceHistory(
                    material_id=None,
                    work_item_id=item.work_item_id,
                    field=field,
                    source_type='QUOTE',
                    material_code=item.code_snapshot,
                    old_value=old_value,
                    new_value=new_value,
                    source_no=quote.quote_no,
                    source_id=item.id,
                    operator_id=operator_id,
                    operator_name=operator_name,
                )
            )

    async def _apply_item_updates(self, db: AsyncSession, item: PmQuoteItem, obj: UpdatePmQuoteItemParam) -> None:
        """把 body 里的快照字段 + 主数据重指定应用到行上（改价除外，走 `_apply_price_change`）。"""
        # 主数据重指定：先重取快照，再让本请求里的显式字段覆盖
        if obj.material_id is not None:
            material, _ = await self._resolve_source(db, material_id=obj.material_id, work_item_id=None)
            item.material_id = material.id
            item.work_item_id = None
            item.item_type = PmQuoteItemType.material.value
            item.code_snapshot = material.code
            item.name_snapshot = material.name_cn
            item.spec_snapshot = material.spec
            item.brand_snapshot = material.brand
            item.unit = material.unit
            item.in_price_snapshot = material.in_price
            item.labor_in_price_snapshot = None
            item.material_unit_price = material.in_price
            item.labor_unit_price = None
            item.labor_match_state = None
        elif obj.work_item_id is not None:
            _, work_item = await self._resolve_source(db, material_id=None, work_item_id=obj.work_item_id)
            item.work_item_id = work_item.id
            item.material_id = None
            item.item_type = PmQuoteItemType.work.value
            item.code_snapshot = work_item.code
            item.name_snapshot = work_item.name_cn
            item.spec_snapshot = None
            item.brand_snapshot = None
            item.unit = work_item.unit
            item.in_price_snapshot = None
            item.labor_in_price_snapshot = work_item.in_price
            item.labor_unit_price = work_item.in_price
            item.material_unit_price = None
            item.match_state = None

        if obj.name is not None:
            item.name_snapshot = obj.name
        if obj.spec is not None:
            item.spec_snapshot = obj.spec
        if obj.brand is not None:
            item.brand_snapshot = obj.brand
        if obj.unit is not None:
            item.unit = obj.unit
        if obj.qty is not None:
            item.qty = obj.qty

        # item_type 单独可编辑（不自动从主数据派生）。判据用 `model_fields_set`：字段可选、
        # 默认 None，光比 `obj.item_type is None` 分不出「没传」和「传了 null 要清成待确认」。
        if 'item_type' in obj.model_fields_set:
            item.item_type = obj.item_type or None  # 空串归一成 None（待确认）
            self._clear_columns_by_item_type(item)

    @staticmethod
    def _clear_columns_by_item_type(item: PmQuoteItem) -> None:
        """按 item_type 清「不再适用」的列，不留「类型是 X 但 Y 价还有值」的幽灵态。"""
        if item.item_type is None:
            # 待确认 = 未归主数据：清主数据 + 两列价 + 两个匹配状态 + 两个快照
            item.material_id = None
            item.work_item_id = None
            item.material_unit_price = None
            item.labor_unit_price = None
            item.match_state = None
            item.labor_match_state = None
            item.in_price_snapshot = None
            item.labor_in_price_snapshot = None
        elif item.item_type == PmQuoteItemType.material.value:
            # 材料：清人工侧
            item.labor_unit_price = None
            item.labor_match_state = None
            item.labor_in_price_snapshot = None
            item.labor_markup_rate = None
        elif item.item_type == PmQuoteItemType.work.value:
            # 人工：清材料侧
            item.material_unit_price = None
            item.match_state = None
            item.in_price_snapshot = None
            item.markup_rate = None

    async def update_item(
        self,
        db: AsyncSession,
        pk: int,
        *,
        item_pk: int,
        obj: UpdatePmQuoteItemParam,
        operator_id: int | None,
        operator_name: str | None,
    ) -> PmQuoteItem:
        """部分更新一行：快照字段直改；改价写历史（报出单 `price_changed=True`）。"""
        quote = await self._get(db, pk)
        self._ensure_items_editable(quote)

        item = await db.scalar(select(PmQuoteItem).where(PmQuoteItem.id == item_pk, PmQuoteItem.deleted == 0))
        if item is None or item.quote_id != quote.id:
            raise errors.NotFoundError(msg=t('error.pm.quote_item_not_found', pk=item_pk))

        await self._apply_item_updates(db, item, obj)

        changed = False
        if obj.material_unit_price is not None and obj.material_unit_price != item.material_unit_price:
            await self._apply_price_change(
                db,
                quote,
                item,
                obj.material_unit_price,
                item.material_unit_price,
                operator_id,
                operator_name,
                kind='material',
            )
            item.material_unit_price = obj.material_unit_price
            changed = True
        if obj.labor_unit_price is not None and obj.labor_unit_price != item.labor_unit_price:
            await self._apply_price_change(
                db,
                quote,
                item,
                obj.labor_unit_price,
                item.labor_unit_price,
                operator_id,
                operator_name,
                kind='labor',
            )
            item.labor_unit_price = obj.labor_unit_price
            changed = True
        if changed and quote.direction == PmQuoteDirection.out.value:
            item.price_changed = True

        # 综合单价 = 两列之和（后端算，覆盖前端传的 unit_price）
        item.unit_price = _sum_unit_price(item.material_unit_price, item.labor_unit_price)
        item.amount = _compute_amount(item.qty, item.unit_price)
        await self._recalc_items(db, quote)
        return item

    async def delete_items(self, db: AsyncSession, pk: int, *, pks: list[int]) -> int:
        """软删指定行，重算 line_no + total_amount。"""
        quote = await self._get(db, pk)
        self._ensure_items_editable(quote)
        items = list(
            (
                await db.scalars(
                    select(PmQuoteItem).where(
                        PmQuoteItem.id.in_(pks), PmQuoteItem.quote_id == quote.id, PmQuoteItem.deleted == 0
                    )
                )
            ).all()
        )
        for item in items:
            item.deleted = item.id
            item.deleted_time = timezone.now()
        if items:
            # 🔴 会话是 `autoflush=False`：软删是 pending 状态，先 flush 再重算，
            # 否则 `_recalc_items` 的 SELECT（deleted == 0）会把刚软删的行又读回来。
            await db.flush()
            await self._recalc_items(db, quote)
        return len(items)

    async def get_quote_list(
        self,
        db: AsyncSession,
        *,
        direction: str | None = None,
        dc: str | None = None,
        pack: str | None = None,
        status: str | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> dict:
        stmt = await pm_quote_dao.get_select(
            direction=direction, dc=dc, pack=pack, status=status, search=search, order_by=order_by, order=order
        )
        page_data = await paging_data(db, stmt)
        page_data['items'] = await self._fill_si_titles(db, page_data.get('items') or [])
        return page_data

    @staticmethod
    async def _fill_si_titles(db: AsyncSession, rows: Sequence[object]) -> list[GetPmQuoteDetail]:
        """整页一次补 `si_no` / `si_title`（`si_id → pm_si.si_no / title`，口径同 `get_quote_detail`）。

        不 join、也不建 relationship：`paging_data()` 拿到的是 `PmQuote` 单表行，这里按
        **当前页**的 `si_id` 集合批量查一次 `pm_si`（`deleted == 0`，软删的视同没关联），
        再逐行填进 DTO。这样 `get_select()` 的 select 结构不动 —— 排序白名单、`search`、
        分页计数（`paging_data` 按行计数）全都不受影响，也没有 N+1。
        """
        details = [GetPmQuoteDetail.model_validate(row) for row in rows]
        si_ids = {d.si_id for d in details if d.si_id is not None}
        if si_ids:
            si_rows = (
                await db.execute(select(PmSi.id, PmSi.si_no, PmSi.title).where(PmSi.id.in_(si_ids), PmSi.deleted == 0))
            ).all()
            si_map = {row.id: (row.si_no, row.title) for row in si_rows}
            for detail in details:
                found = si_map.get(detail.si_id) if detail.si_id is not None else None
                if found is not None:
                    detail.si_no, detail.si_title = found
        return details

    # ── 写 ────────────────────────────────────────────────────────────────────────

    async def create_quote(
        self,
        db: AsyncSession,
        *,
        direction: str,
        dc: str,
        pack: str,
        in_no: str | None = None,
        si_id: int | None = None,
        party_id: int | None = None,
        remark: str | None = None,
    ) -> PmQuote:
        from backend.plugin.pm.service.doc_seq_service import doc_seq_service

        doc_type = 'QIN' if direction == 'IN' else 'QTN'
        quote_no = await doc_seq_service.next_number(db, project=PROJECT_CODE, dc=dc, pack=pack, doc_type=doc_type)
        quote = PmQuote(
            direction=direction,
            dc=dc,
            pack=pack,
            quote_no=quote_no,
            in_no=in_no,
            si_id=si_id,
            party_id=party_id,
            remark=remark,
        )
        db.add(quote)
        await db.flush()
        return quote

    async def update_quote(self, db: AsyncSession, pk: int, obj: UpdatePmQuoteParam) -> int:
        await self._get(db, pk)
        return await pm_quote_dao.update(db, pk, obj)

    async def delete_quotes(self, db: AsyncSession, pks: list[int]) -> int:
        return await pm_quote_dao.delete(db, pks)

    # ── 确认落库 ───────────────────────────────────────────────────────────────────

    async def confirm_quote(
        self,
        db: AsyncSession,
        pk: int,
        *,
        lines: list[QuoteLine],
        currency: str,
        confirmed_by: str,
        operator_id: int | None,
        operator_name: str | None,
    ) -> PmQuote:
        """确认：合并 → 写行 → 改材料价 + 历史 → 状态 CONFIRMED。

        这是**唯一**写行的入口（「不确认不写库」）。`lines` 是前端确认时传回的最终行
        （已经过用户逐行改价 / 指定段）。落库前再合并一次 —— 前端即使把同料拆成多行，
        这里也按合并口径收成一行（方案 §4「界面手工加同料走同一合并」）。
        """
        quote = await self._get(db, pk)
        if quote.status == PmQuoteStatus.confirmed.value:
            raise errors.RequestError(msg=t('error.pm.quote_already_confirmed', quote_no=quote.quote_no))

        merged = merge_lines(lines)

        # 先按 material_id / work_item_id 批量加载主数据（写价/快照要用 ORM 对象，避免逐行往返）
        material_ids = {ln.material_id for ln in merged if ln.material_id is not None}
        work_item_ids = {ln.work_item_id for ln in merged if ln.work_item_id is not None}
        materials: dict[int, PmMaterial] = {}
        if material_ids:
            for m in (await db.scalars(select(PmMaterial).where(PmMaterial.id.in_(material_ids)))).all():
                materials[m.id] = m
        work_items: dict[int, PmWorkItem] = {}
        if work_item_ids:
            for w in (await db.scalars(select(PmWorkItem).where(PmWorkItem.id.in_(work_item_ids)))).all():
                work_items[w.id] = w

        # 清掉本单已有的行（重确认的幂等性），再逐行写
        await pm_quote_item_dao.delete_by_quote(db, pk)

        total = Decimal(0)
        for idx, line in enumerate(merged, start=1):
            material = materials.get(line.material_id) if line.material_id is not None else None
            work_item = work_items.get(line.work_item_id) if line.work_item_id is not None else None

            # 两列价各自判 PRICE_CONFLICT 保持原价 → 综合价 = 材料 + 人工 → 金额（单位不一致留空）
            material_price, labor_price, unit_price, amount = _resolve_line_prices(line, material, work_item)

            # 快照：主数据现在是什么，就存什么 —— 之后改了不影响历史单据（T9）
            code_snapshot = material.code if material else None
            name_snapshot = material.name_cn if material else (line.name or '')
            unit_snapshot = material.unit if material else line.unit
            in_price_snapshot = material.in_price if material else None
            labor_in_price_snapshot = work_item.in_price if work_item else None

            # 改材料价 + 写历史（source_type=QUOTE、source_no=单号）。
            # PRICE_UPDATE：原价 0/空 → 直接写；PRICE_CONFLICT：用户点了才写；其余不写
            should_write_price = (
                material is not None
                and line.material_unit_price is not None
                and (
                    line.match_state == PmMatchState.price_update.value
                    or (line.match_state == PmMatchState.price_conflict.value and line.price_changed)
                )
            )
            if should_write_price:
                await price_service.apply_price_change(
                    db,
                    material=material,
                    field=IN_PRICE,
                    new_value=line.material_unit_price,
                    source_type='QUOTE',
                    source_no=quote.quote_no,
                    operator_id=operator_id,
                    operator_name=operator_name,
                )

            # 改人工价 + 写历史（对称材料价）：PRICE_UPDATE 直接写、PRICE_CONFLICT 点了才写；
            # work_item 没有 price_source / material_code，直接构造历史行 + 就地改 in_price
            should_write_labor_price = (
                work_item is not None
                and line.labor_unit_price is not None
                and (
                    line.labor_match_state == PmMatchState.price_update.value
                    or (line.labor_match_state == PmMatchState.price_conflict.value and line.price_changed)
                )
            )
            if should_write_labor_price:
                db.add(
                    PmPriceHistory(
                        material_id=None,
                        work_item_id=work_item.id,
                        field=IN_PRICE,
                        source_type='QUOTE',
                        material_code=work_item.code,
                        old_value=work_item.in_price,
                        new_value=line.labor_unit_price,
                        source_no=quote.quote_no,
                        operator_id=operator_id,
                        operator_name=operator_name,
                    )
                )
                work_item.in_price = line.labor_unit_price

            item = PmQuoteItem(
                quote_id=quote.id,
                line_no=idx,
                name_snapshot=name_snapshot,
                item_type=line.item_type,
                material_id=line.material_id,
                work_item_id=line.work_item_id,
                code_snapshot=code_snapshot,
                spec_snapshot=line.spec,
                brand_snapshot=line.brand,
                unit=unit_snapshot,
                qty=line.qty,
                unit_price=unit_price,
                amount=amount,
                merge_note=line.merge_note,
                in_price_snapshot=in_price_snapshot,
                source_item_id=None,
                price_changed=line.price_changed,
                match_state=line.match_state,
                material_unit_price=material_price,
                labor_unit_price=labor_price,
                labor_match_state=line.labor_match_state,
                labor_in_price_snapshot=labor_in_price_snapshot,
            )
            db.add(item)
            total += amount or Decimal(0)

        quote.status = PmQuoteStatus.confirmed.value
        quote.currency = currency
        quote.total_amount = total
        quote.confirmed_by = confirmed_by
        quote.confirmed_at = timezone.now()
        await db.flush()
        return quote

    # ── 匹配（零副作用）───────────────────────────────────────────────────────────

    async def match_lines(self, db: AsyncSession, lines: list[QuoteLine]) -> list[QuoteLine]:
        """逐行算 `match_state`（只读材料表，不写库 —— T7 覆盖「不确认不写库」）。"""
        return await match_lines(db, lines)

    # ── 附件 ──────────────────────────────────────────────────────────────────────

    async def add_file(
        self,
        db: AsyncSession,
        pk: int,
        *,
        file: UploadFile,
        kind: str,
        user_id: int,
    ) -> PmQuoteFile:
        quote = await self._get(db, pk)
        if not kind:
            kind = 'ATTACH'
        saved = await file_service.upload(db=db, file=file, user_id=user_id)
        quote_file = PmQuoteFile(quote_id=quote.id, file_id=saved.id, kind=kind, name=saved.original_name)
        db.add(quote_file)
        await db.flush()
        return quote_file

    async def list_files(self, db: AsyncSession, pk: int) -> list[GetPmQuoteFileDetail]:
        await self._get(db, pk)
        rows = list(
            (
                await db.scalars(
                    select(PmQuoteFile)
                    .where(PmQuoteFile.quote_id == pk, PmQuoteFile.deleted == 0)
                    .order_by(PmQuoteFile.id.asc())
                )
            ).all()
        )
        return [GetPmQuoteFileDetail.model_validate(row) for row in rows]


quote_service: QuoteService = QuoteService()
