"""报出报价单服务（M5）：由一张 IN 生成 OUT → 加价率 → 逐项改价 → 确认锁定 → 发送。

关键口径（方案 §5 / §6 + M5 卡片）：

- **1:1 生成**：`generate_out` 由一张已确认的 IN 单生成一张 OUT，逐行复制快照，
  `source_item_id` 记对应 IN 行，`in_price_snapshot` = 生成那一刻 IN 行的报入价（`unit_price`）。
  一期不做跨 IN 合并。
- **加价率按类别可配置**（参数配置组 `PM`）：
  - 材料按 `pm_material.category`，key `PM_MARKUP_MATERIAL`（JSON：类别 → 百分比）。
  - 工作量按 `pm_work_item.discipline`，key `PM_MARKUP_WORK`（JSON：专业 → 百分比）。
  - 未配置 / 某类别没匹配上 → `markup_rate=NULL`、按 0% 生成（报出价 = 报入价），
    显式标「加价率未配置」——`markup_rate` 是 NULL 而不是 0，0% 不会长得像已加过价。
- **逐项改价**：`update_items` 只允许 DRAFT。改过的行 `price_changed=True`，
  MATERIAL 行写 `pm_price_history`（`field=out_price`、`source_type=QUOTE`、`source_no=报出单号`）。
  WORK 行无材料主数据，不写历史（`pm_price_history.material_id` 非空）。
- **确认锁定**：`confirm_out` 只做 `DRAFT → CONFIRMED`，落 `confirmed_by` / `confirmed_at`，
  之后任何改行都明确报错（不静默）。一期不做版本。
- **发送**：`send_out` 要求 CONFIRMED，导 xlsx（两 sheet、报出价）作为邮件附件，写 `pm_mail_log`，
  状态 `CONFIRMED → SENT`。一期不做服务端 PDF，不带 PDF。
- **出件**：复用 M4 的 `quote_export.build_quote_xlsx`（Materials / Works 两 sheet 各带小计 + 末尾总计），
  单价列就是报出价（`unit_price`）。

事务归属：本服务**不提交**，`db` 是调用方的会话（同 `quote_service`）。
"""

from __future__ import annotations

import json

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import select

from backend.common.exception import errors
from backend.common.i18n import t
from backend.plugin.config.crud.crud_config import config_dao
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.model.price_history import PmPriceHistory
from backend.plugin.pm.crud.crud_quote import pm_quote_dao, pm_quote_item_dao
from backend.plugin.pm.enums import PmQuoteDirection, PmQuoteStatus
from backend.plugin.pm.model import PmQuote, PmQuoteItem, PmWorkItem
from backend.plugin.pm.service.doc_seq_service import doc_seq_service
from backend.plugin.pm.service.mail_service import pm_mail_service
from backend.plugin.pm.service.quote_export import build_quote_xlsx
from backend.plugin.pm.service.quote_parser import _sum_unit_price
from backend.utils.timezone import timezone

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from backend.plugin.pm.schema.quote import UpdatePmQuoteItemParam

#: 项目代号 —— 编号格式写死 `BKK03-<DC>[-FITOUT]-DRT-QTN-<NNN>`（与 M1 同一口径）
PROJECT_CODE = 'BKK03'

#: 加价率参数配置（组 `PM`）的键。值是 JSON 对象：类别 / 专业 → 百分比（"15" = 15%）。
MARKUP_MATERIAL_KEY = 'PM_MARKUP_MATERIAL'
MARKUP_WORK_KEY = 'PM_MARKUP_WORK'

#: 参数配置组 `PM`（`ConfigType.pm`）
CONFIG_TYPE_PM = 'PM'

#: 报出价单价 / 金额的精度（`Numeric(14, 4)`）
PRICE_QUANT = Decimal('0.0001')


def _compute_out_price(in_price: Decimal | None, rate: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
    """报入价 × (1 + 加价率) → 报出价。

    `rate=None` 表示「加价率未配置」→ 按 0% 生成，报出价 = 报入价，返回 `(in_price, None)`。
    报入价本身为空（还报过价）时，报出价也为空。
    """
    if in_price is None:
        return None, rate
    if rate is None:
        return in_price, None
    out_price = (in_price * (Decimal(1) + rate / Decimal(100))).quantize(PRICE_QUANT)
    return out_price, rate


def _parse_markup_map(raw: str | None) -> dict[str, Decimal]:
    """把一个参数配置值（JSON：`{"BMS控制柜": "15"}`）解析成 `类别 → Decimal` 表。

    值脏了 / 空 / 非法 JSON 一律回空表 —— 一条脏配置不能挡住整张单生成（同 `load_config`
    的「单条脏数据不拖垮整个请求」口径），只是这一类全部落「未配置」。
    """
    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    result: dict[str, Decimal] = {}
    for key, value in data.items():
        try:
            result[str(key)] = Decimal(str(value))
        except (ValueError, TypeError, ArithmeticError):
            continue
    return result


async def _load_markup_map(db: AsyncSession, key: str) -> dict[str, Decimal]:
    """从参数配置组 `PM` 里读指定 key 的 JSON 映射。没配 → 空表。"""
    rows = await config_dao.get_all(db, type=CONFIG_TYPE_PM)
    for row in rows:
        if getattr(row, 'key', None) == key:
            return _parse_markup_map(getattr(row, 'value', None))
    return {}


async def _load_markup_sources(
    db: AsyncSession, source_items: list[PmQuoteItem]
) -> tuple[dict[int, PmMaterial], dict[int, PmWorkItem]]:
    """批量加载 IN 行引用的材料 / 工作量主数据（只为取 category / discipline 算加价率）。"""
    material_ids = {it.material_id for it in source_items if it.material_id is not None}
    work_item_ids = {it.work_item_id for it in source_items if it.work_item_id is not None}
    materials: dict[int, PmMaterial] = {}
    work_items: dict[int, PmWorkItem] = {}
    if material_ids:
        for m in (await db.scalars(select(PmMaterial).where(PmMaterial.id.in_(material_ids)))).all():
            materials[m.id] = m
    if work_item_ids:
        for w in (await db.scalars(select(PmWorkItem).where(PmWorkItem.id.in_(work_item_ids)))).all():
            work_items[w.id] = w
    return materials, work_items


class QuoteOutService:
    """报出报价单服务类。"""

    @staticmethod
    async def _get(db: AsyncSession, pk: int) -> PmQuote:
        quote = await pm_quote_dao.get(db, pk)
        if not quote:
            raise errors.NotFoundError(msg=t('error.pm.quote_not_found', pk=pk))
        return quote

    # ── 生成（IN → OUT）───────────────────────────────────────────────────────────

    async def generate_out(self, db: AsyncSession, pk: int) -> PmQuote:
        """由一张 IN 单生成一张 OUT 单（DRAFT）。

        要求 IN 单已确认（行在 confirm 时才落库），逐行复制快照并计算加价率后的报出价。
        """
        source = await self._get(db, pk)
        if source.direction != PmQuoteDirection.in_.value:
            raise errors.RequestError(msg=t('error.pm.quote_generate_out_requires_in', quote_no=source.quote_no))
        if source.status != PmQuoteStatus.confirmed.value:
            raise errors.RequestError(msg=t('error.pm.quote_in_not_confirmed', quote_no=source.quote_no))

        source_items = await pm_quote_item_dao.list_by_quote(db, pk)
        if not source_items:
            raise errors.RequestError(msg=t('error.pm.quote_no_items', quote_no=source.quote_no))

        # 「1:1」的反向守卫：一张报入单只能生成一张报出单。先在 service 层挡住并给出**已有的那张单号**
        # （唯一约束是最后一道，它只会说 duplicate key，看不出跟哪张单撞了）。
        existing_out = await db.scalar(
            select(PmQuote).where(
                PmQuote.source_quote_id == source.id,
                PmQuote.deleted == 0,
            )
        )
        if existing_out is not None:
            raise errors.RequestError(
                msg=t('error.pm.quote_out_already_generated', quote_no=source.quote_no, out_no=existing_out.quote_no)
            )

        materials, work_items = await _load_markup_sources(db, source_items)
        material_markup = await _load_markup_map(db, MARKUP_MATERIAL_KEY)
        work_markup = await _load_markup_map(db, MARKUP_WORK_KEY)

        quote_no = await doc_seq_service.next_number(
            db, project=PROJECT_CODE, dc=source.dc, pack=source.pack, doc_type='QTN'
        )
        out_quote = PmQuote(
            direction=PmQuoteDirection.out.value,
            dc=source.dc,
            pack=source.pack,
            quote_no=quote_no,
            in_no=None,
            si_id=source.si_id,
            source_quote_id=source.id,
            party_id=None,
            currency=source.currency or 'RMB',
            remark=None,
        )
        db.add(out_quote)
        await db.flush()

        total = Decimal(0)
        for idx, src in enumerate(source_items, start=1):
            # 材料加价率 / 人工加价率分开查（category / discipline）
            material_rate = None
            work_rate = None
            if src.material_id is not None:
                material = materials.get(src.material_id)
                if material is not None and material.category:
                    material_rate = material_markup.get(material.category)
            if src.work_item_id is not None:
                work = work_items.get(src.work_item_id)
                if work is not None and work.discipline:
                    work_rate = work_markup.get(work.discipline)

            # 两列价各自乘各自加价率；未配置 → 0% + rate=NULL（显式「未配置」）
            material_in_price = src.material_unit_price
            material_out_price, material_markup_rate = _compute_out_price(material_in_price, material_rate)
            labor_in_price = src.labor_unit_price
            labor_out_price, labor_markup_rate = _compute_out_price(labor_in_price, work_rate)

            unit_price = _sum_unit_price(material_out_price, labor_out_price)
            amount = (
                (src.qty * unit_price).quantize(PRICE_QUANT) if src.qty is not None and unit_price is not None else None
            )

            item = PmQuoteItem(
                quote_id=out_quote.id,
                line_no=idx,
                name_snapshot=src.name_snapshot,
                item_type=src.item_type,
                material_id=src.material_id,
                work_item_id=src.work_item_id,
                code_snapshot=src.code_snapshot,
                spec_snapshot=src.spec_snapshot,
                brand_snapshot=src.brand_snapshot,
                unit=src.unit,
                qty=src.qty,
                unit_price=unit_price,
                amount=amount,
                merge_note=None,
                in_price_snapshot=material_in_price,
                labor_in_price_snapshot=labor_in_price,
                source_item_id=src.id,
                markup_rate=material_markup_rate,
                labor_markup_rate=labor_markup_rate,
                price_changed=False,
                match_state=None,
                material_unit_price=material_out_price,
                labor_unit_price=labor_out_price,
            )
            db.add(item)
            total += amount or Decimal(0)

        out_quote.total_amount = total
        await db.flush()
        return out_quote

    # ── 逐项改价（DRAFT）──────────────────────────────────────────────────────────

    async def update_items(
        self,
        db: AsyncSession,
        pk: int,
        *,
        items: list[UpdatePmQuoteItemParam],
        operator_id: int | None,
        operator_name: str | None,
    ) -> PmQuote:
        """逐项改价（DRAFT / CONFIRMED 都放行，只拦 SENT）。改过的行 `price_changed=True`，MATERIAL 行写价格历史。"""
        quote = await self._get(db, pk)
        if quote.direction != PmQuoteDirection.out.value:
            raise errors.RequestError(msg=t('error.pm.quote_items_out_only', quote_no=quote.quote_no))
        if quote.status == PmQuoteStatus.sent.value:
            raise errors.RequestError(msg=t('error.pm.quote_sent_locked', quote_no=quote.quote_no))

        existing = {it.id: it for it in await pm_quote_item_dao.list_by_quote(db, pk)}
        for upd in items:
            item = existing.get(upd.id)
            if item is None:
                raise errors.NotFoundError(msg=t('error.pm.quote_item_not_found', pk=upd.id))

            if upd.qty is not None:
                item.qty = upd.qty

            # 改材料价 → 材料历史（material_id 非空）；改人工价 → 人工历史（work_item_id 非空）
            if upd.material_unit_price is not None and upd.material_unit_price != item.material_unit_price:
                if item.material_id is not None:
                    db.add(
                        self._price_history(
                            quote,
                            item,
                            upd.material_unit_price,
                            old_value=item.material_unit_price,
                            material_id=item.material_id,
                            work_item_id=None,
                            operator_id=operator_id,
                            operator_name=operator_name,
                        )
                    )
                item.price_changed = True
                item.material_unit_price = upd.material_unit_price

            if upd.labor_unit_price is not None and upd.labor_unit_price != item.labor_unit_price:
                if item.work_item_id is not None:
                    db.add(
                        self._price_history(
                            quote,
                            item,
                            upd.labor_unit_price,
                            old_value=item.labor_unit_price,
                            material_id=None,
                            work_item_id=item.work_item_id,
                            operator_id=operator_id,
                            operator_name=operator_name,
                        )
                    )
                item.price_changed = True
                item.labor_unit_price = upd.labor_unit_price

            # 综合价 = 材料 + 人工（后端算，忽略前端传的综合价）
            item.unit_price = _sum_unit_price(item.material_unit_price, item.labor_unit_price)
            item.amount = (
                (item.qty * item.unit_price).quantize(PRICE_QUANT)
                if item.qty is not None and item.unit_price is not None
                else None
            )

        quote.total_amount = sum(
            (it.amount or Decimal(0) for it in await pm_quote_item_dao.list_by_quote(db, pk)), start=Decimal(0)
        )
        await db.flush()
        return quote

    @staticmethod
    def _price_history(
        quote: PmQuote,
        item: PmQuoteItem,
        new_value: Decimal,
        *,
        old_value: Decimal | None,
        material_id: int | None,
        work_item_id: int | None,
        operator_id: int | None,
        operator_name: str | None,
    ) -> PmPriceHistory:
        """报出单改价写 `pm_price_history`：材料行记 material_id、人工行记 work_item_id（二者必居其一）。"""
        return PmPriceHistory(
            material_id=material_id,
            work_item_id=work_item_id,
            field='out_price',
            source_type='QUOTE',
            material_code=item.code_snapshot,
            old_value=old_value,
            new_value=new_value,
            source_no=quote.quote_no,
            source_id=item.id,
            operator_id=operator_id,
            operator_name=operator_name,
        )

    # ── 确认锁定 ───────────────────────────────────────────────────────────────────

    async def confirm_out(self, db: AsyncSession, pk: int, *, confirmed_by: str) -> PmQuote:
        """确认：`DRAFT → CONFIRMED`，落确认人 / 时间。之后行锁定不可改。"""
        quote = await self._get(db, pk)
        if quote.direction != PmQuoteDirection.out.value:
            raise errors.RequestError(msg=t('error.pm.quote_confirm_out_only', quote_no=quote.quote_no))
        if quote.status == PmQuoteStatus.confirmed.value:
            raise errors.RequestError(msg=t('error.pm.quote_already_confirmed', quote_no=quote.quote_no))
        if quote.status != PmQuoteStatus.draft.value:
            raise errors.RequestError(msg=t('error.pm.quote_already_confirmed', quote_no=quote.quote_no))

        quote.status = PmQuoteStatus.confirmed.value
        quote.confirmed_by = confirmed_by
        quote.confirmed_at = timezone.now()
        await db.flush()
        return quote

    # ── 发送（CONFIRMED → SENT，带 xlsx 附件）─────────────────────────────────────

    async def send_out(
        self,
        db: AsyncSession,
        pk: int,
        *,
        to_addrs: list[str] | None = None,
        cc_addrs: list[str] | None = None,
        operator_id: int | None = None,
    ) -> PmQuote:
        """发送：导 xlsx（两 sheet 报出价）作为附件发信，`CONFIRMED → SENT`，写 `pm_mail_log`。"""
        quote = await self._get(db, pk)
        if quote.direction != PmQuoteDirection.out.value:
            raise errors.RequestError(msg=t('error.pm.quote_send_out_only', quote_no=quote.quote_no))
        if quote.status != PmQuoteStatus.confirmed.value:
            raise errors.RequestError(msg=t('error.pm.quote_send_requires_confirmed', quote_no=quote.quote_no))

        to_addrs = to_addrs or await self._default_recipients(db)
        if not to_addrs:
            raise errors.RequestError(msg=t('error.pm.quote_no_recipients', quote_no=quote.quote_no))

        items = await pm_quote_item_dao.list_by_quote(db, pk)
        xlsx = build_quote_xlsx(quote, items)
        await pm_mail_service.send_quote(
            db=db,
            quote=quote,
            to_addrs=to_addrs,
            cc_addrs=cc_addrs,
            operator_id=operator_id,
            xlsx=xlsx,
            filename=f'{quote.quote_no}.xlsx',
        )

        quote.status = PmQuoteStatus.sent.value
        quote.sent_at = timezone.now()
        await db.flush()
        return quote

    @staticmethod
    async def _default_recipients(db: AsyncSession) -> list[str]:
        """从启用的往来单位里收集收件邮箱（多行 / 逗号拆分，同 SI）。"""
        from backend.plugin.pm.crud.crud_party import pm_party_dao

        rows = await pm_party_dao.get_select(active=True)
        addrs: list[str] = []
        for party in (await db.scalars(rows)).all():
            for line in (party.email or '').replace(',', '\n').splitlines():
                value = line.strip()
                if value and value not in addrs:
                    addrs.append(value)
        return addrs


quote_out_service: QuoteOutService = QuoteOutService()
