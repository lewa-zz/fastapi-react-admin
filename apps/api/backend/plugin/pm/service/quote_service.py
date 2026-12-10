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
from typing import TYPE_CHECKING

from sqlalchemy import select

from backend.app.admin.service.file_service import file_service
from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import paging_data
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.service.price_service import IN_PRICE, price_service
from backend.plugin.pm.crud.crud_quote import pm_quote_dao, pm_quote_item_dao
from backend.plugin.pm.enums import PmMatchState, PmQuoteStatus
from backend.plugin.pm.model import PmParty, PmQuote, PmQuoteFile, PmQuoteItem, PmSi
from backend.plugin.pm.schema.quote import GetPmQuoteDetail, GetPmQuoteFileDetail
from backend.plugin.pm.service.quote_parser import ParsedLine, _compute_amount, _norm
from backend.utils.timezone import timezone

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from fastapi import UploadFile
    from sqlalchemy.ext.asyncio import AsyncSession

    from backend.plugin.pm.schema.quote import UpdatePmQuoteParam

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
    )


def _first_matching(materials: list[PmMaterial], predicate: Callable[[PmMaterial], bool]) -> PmMaterial | None:
    """返回第一个满足谓词的材料。"""
    return next((m for m in materials if predicate(m)), None)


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


def _compute_match_state(material: PmMaterial | None, line: QuoteLine) -> str | None:
    """四态。材料都找不到 → NO_MATERIAL；否则按价格关系判。

    价格没读到（unit_price 为 None）时只判「是否找得到材料」，不判价格 —— 找不到价
    格就没法说冲突 / 更新，返回 MATCHED（认得材料、价另说）。
    """
    if material is None:
        return PmMatchState.no_material.value
    new_price = line.unit_price
    if new_price is None:
        return PmMatchState.matched.value
    old_price = material.in_price
    if old_price is None or old_price == 0:
        return PmMatchState.price_update.value
    if old_price == new_price:
        return PmMatchState.matched.value
    return PmMatchState.price_conflict.value


async def match_lines(db: AsyncSession, lines: list[QuoteLine]) -> list[QuoteLine]:
    """逐行算 `match_state`（**零副作用**：只读材料表，不写库、不改主数据）。"""
    if not lines:
        return []
    materials = list(
        (await db.scalars(select(PmMaterial).where(PmMaterial.deleted == 0, PmMaterial.active.is_(True)))).all()
    )
    out: list[QuoteLine] = []
    for line in lines:
        if line.item_type == 'MATERIAL':
            material = _match_material(materials, line)
            line.material_id = material.id if material else None
            line.material_in_price = material.in_price if material else None
            line.match_state = _compute_match_state(material, line)
        else:
            # WORK / 待确认行不做材料匹配（工作量匹配属后续里程碑）
            line.material_id = None
            line.match_state = None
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
    )
    return merged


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

        # 先按 material_id 批量把材料加载出来（写价要用 ORM 对象，避免逐行往返）
        material_ids = {ln.material_id for ln in merged if ln.material_id is not None}
        materials: dict[int, PmMaterial] = {}
        if material_ids:
            for m in (await db.scalars(select(PmMaterial).where(PmMaterial.id.in_(material_ids)))).all():
                materials[m.id] = m

        # 清掉本单已有的行（重确认的幂等性），再逐行写
        await pm_quote_item_dao.delete_by_quote(db, pk)

        total = Decimal(0)
        for idx, line in enumerate(merged, start=1):
            material = materials.get(line.material_id) if line.material_id is not None else None
            amount = line.amount if line.amount is not None else _compute_amount(line.qty, line.unit_price)

            # 快照：主数据现在是什么，就存什么 —— 之后改了不影响历史单据（T9）
            code_snapshot = material.code if material else None
            name_snapshot = material.name_cn if material else (line.name or '')
            unit_snapshot = material.unit if material else line.unit
            in_price_snapshot = material.in_price if material else None

            # PRICE_CONFLICT 默认保持原价（方案 §4「默认保持原价，点了才改」）：行的单价落
            # 材料的原价，只有用户点了「采用新价」（price_changed=True）才落新价
            final_price = line.unit_price
            if (
                material is not None
                and line.match_state == PmMatchState.price_conflict.value
                and not line.price_changed
            ):
                final_price = material.in_price

            # 改材料价 + 写历史（source_type=QUOTE、source_no=单号）。
            # PRICE_UPDATE：原价 0/空 → 直接写；PRICE_CONFLICT：用户点了才写；MATCHED / NO_MATERIAL 不写
            should_write_price = (
                material is not None
                and line.unit_price is not None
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
                    new_value=line.unit_price,
                    source_type='QUOTE',
                    source_no=quote.quote_no,
                    operator_id=operator_id,
                    operator_name=operator_name,
                )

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
                unit_price=final_price,
                amount=amount,
                merge_note=line.merge_note,
                in_price_snapshot=in_price_snapshot,
                source_item_id=None,
                price_changed=line.price_changed,
                match_state=line.match_state,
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
