"""报价单 + 报价行的请求 / 响应模型。"""

from datetime import datetime
from decimal import Decimal

from pydantic import ConfigDict, Field

from backend.common.schema import ColumnLengthChecked, SchemaBase
from backend.plugin.pm.model.quote import PmQuote


class CreatePmQuoteParam(ColumnLengthChecked, SchemaBase):
    __sa_model__ = PmQuote

    direction: str = Field('IN', description='方向（IN 报入 / OUT 报出）')
    dc: str = Field(description='数据中心代号（DC1–DC5）')
    pack: str = Field(description='标段（MAIN 主楼 / FITOUT）')
    in_no: str | None = Field(None, description='对方编号（仅报入，可空）')
    si_id: int | None = Field(None, description='关联 SI 指令单 ID')
    party_id: int | None = Field(None, description='往来单位 ID')
    remark: str | None = Field(None, description='备注')


class UpdatePmQuoteParam(ColumnLengthChecked, SchemaBase):
    __sa_model__ = PmQuote

    # 🔴 无 quote_no —— 编号由后端创建时生成，一旦落库不可改（T4 同口径）
    dc: str | None = Field(None, description='数据中心代号')
    pack: str | None = Field(None, description='标段')
    in_no: str | None = Field(None, description='对方编号')
    si_id: int | None = Field(None, description='关联 SI 指令单 ID')
    party_id: int | None = Field(None, description='往来单位 ID')
    remark: str | None = Field(None, description='备注')


class DeletePmQuoteParam(SchemaBase):
    pks: list[int] = Field(description='报价单 ID 列表')


class GetPmQuoteDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='报价单 ID')
    direction: str = Field(description='方向（IN / OUT）')
    dc: str = Field(description='数据中心代号')
    pack: str = Field(description='标段')
    quote_no: str = Field(description='报价单编号')
    in_no: str | None = Field(None, description='对方编号')
    si_id: int | None = Field(None, description='关联 SI 指令单 ID')
    party_id: int | None = Field(None, description='往来单位 ID')
    si_no: str | None = Field(None, description='指令单编号')
    si_title: str | None = Field(None, description='指令单标题')
    party_name: str | None = Field(None, description='往来单位名称')
    status: str = Field(description='状态')
    currency: str = Field(description='币种')
    total_amount: Decimal | None = Field(None, description='汇总金额')
    confirmed_by: str | None = Field(None, description='确认人')
    confirmed_at: datetime | None = Field(None, description='确认时间')
    sent_at: datetime | None = Field(None, description='发送时间')
    remark: str | None = Field(None, description='备注')
    created_time: datetime = Field(description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')


class GetPmQuoteFileDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='附件记录 ID')
    quote_id: int = Field(description='报价单 ID')
    file_id: int = Field(description='文件 ID（sys_file）')
    kind: str = Field(description='附件类型')
    name: str = Field(description='原始文件名')
    created_time: datetime = Field(description='创建时间')


class GetPmQuoteItemDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='报价行 ID')
    quote_id: int = Field(description='报价单 ID')
    line_no: int = Field(description='行号')
    item_type: str | None = Field(None, description='类型（MATERIAL / WORK；空=待确认）')
    material_id: int | None = Field(None, description='材料 ID')
    work_item_id: int | None = Field(None, description='工作量项 ID')
    code_snapshot: str | None = Field(None, description='材料编号（快照）')
    name_snapshot: str = Field(description='名称（快照）')
    spec_snapshot: str | None = Field(None, description='规格（快照）')
    brand_snapshot: str | None = Field(None, description='品牌（快照）')
    unit: str | None = Field(None, description='单位（快照）')
    qty: Decimal | None = Field(None, description='数量')
    material_unit_price: Decimal | None = Field(None, description='材料单价')
    labor_unit_price: Decimal | None = Field(None, description='人工单价')
    unit_price: Decimal | None = Field(None, description='综合单价（= 材料 + 人工，后端算）')
    amount: Decimal | None = Field(None, description='金额')
    merge_note: str | None = Field(None, description='合并说明')
    in_price_snapshot: Decimal | None = Field(None, description='材料报入价（快照）')
    labor_in_price_snapshot: Decimal | None = Field(None, description='人工报入价快照')
    source_item_id: int | None = Field(None, description='来源行 ID（报出引用报入行）')
    markup_rate: Decimal | None = Field(None, description='材料加价率（%，空=未配置）')
    labor_markup_rate: Decimal | None = Field(None, description='人工加价率（%，空=未配置）')
    price_changed: bool = Field(description='是否手工调价')
    match_state: str | None = Field(None, description='材料匹配状态')
    labor_match_state: str | None = Field(None, description='人工匹配状态')


class QuoteLineSchema(SchemaBase):
    """报价行（解析 + 匹配结果）。解析预览返回、确认请求回传都走这一份。"""

    line_no: int | None = Field(None, description='源文档序号')
    row_no: int = Field(description='源文档行号')
    item_type: str | None = Field(None, description='类型（MATERIAL / WORK；空=待确认）')
    name: str | None = Field(None, description='名称')
    spec: str | None = Field(None, description='规格')
    brand: str | None = Field(None, description='品牌')
    unit: str | None = Field(None, description='单位')
    qty: Decimal | None = Field(None, description='数量')
    unit_price: Decimal | None = Field(None, description='单价')
    amount: Decimal | None = Field(None, description='金额（后端算）')
    remark: str | None = Field(None, description='备注')
    delivery: str | None = Field(None, description='交货周期')
    material_id: int | None = Field(None, description='匹配到的材料 ID')
    work_item_id: int | None = Field(None, description='工作量项 ID')
    match_state: str | None = Field(None, description='匹配状态')
    price_changed: bool = Field(False, description='是否手工调价')
    merge_note: str | None = Field(None, description='合并说明')
    material_in_price: Decimal | None = Field(None, description='匹配材料的当前报入价（原价 vs 新价用，不落库）')


class ParsePmQuoteResponse(SchemaBase):
    """上传解析的预览结果（零副作用 —— 只出这份结构，不写库）。"""

    currency: str = Field(description='币种（从表头识别，默认 RMB）')
    title: str | None = Field(None, description='单据标题')
    warnings: list[str] = Field(default_factory=list, description='解析警告（读不懂的地方）')
    skipped_rows: int = Field(0, description='跳过的小计 / 合计 / 备注 / 空行数')
    lines: list[QuoteLineSchema] = Field(default_factory=list, description='解析 + 匹配后的行')


class ConfirmPmQuoteParam(SchemaBase):
    """确认落库请求：前端传回最终行（已经逐行确认 / 改价 / 指定段）。

    报出（OUT）确认时不需要行 —— 行在 generate-out + 逐项改里已经落库，确认只是锁定。
    """

    currency: str = Field('RMB', description='币种')
    lines: list[QuoteLineSchema] = Field(default_factory=list, description='最终行列表（报出确认时为空）')


class UpdatePmQuoteItemsParam(SchemaBase):
    """报出单逐项改价。改过的行 price_changed=True 并写价格历史。"""

    items: list['UpdatePmQuoteItemParam'] = Field(description='要改的行列表')


class UpdatePmQuoteItemParam(SchemaBase):
    """明细行部分更新（所有字段可选）。

    - 单行改行（`PUT /quote/{pk}/items/{item_pk}`）：id 走路径，body 里 `id` 不读；
    - 报出单逐项改价（`PUT /quote/{pk}/items`）：靠 `id` 定位行，`unit_price` / `qty` 是要改到的值。
    """

    id: int | None = Field(None, description='报价行 ID（报出单逐项改价时传）')
    item_type: str | None = Field(None, description='类型（MATERIAL / WORK；空=待确认）')
    name: str | None = Field(None, description='名称（快照）')
    spec: str | None = Field(None, description='规格（快照）')
    brand: str | None = Field(None, description='品牌（快照）')
    unit: str | None = Field(None, description='单位（快照）')
    qty: Decimal | None = Field(None, description='数量')
    material_unit_price: Decimal | None = Field(None, description='材料单价')
    labor_unit_price: Decimal | None = Field(None, description='人工单价')
    unit_price: Decimal | None = Field(None, description='单价（综合价，后端按两列重算）')
    material_id: int | None = Field(None, description='材料 ID')
    work_item_id: int | None = Field(None, description='工作量项 ID')


class AddPmQuoteItemParam(SchemaBase):
    """新增明细行。`material_id` / `work_item_id` / `name` 至少给一样。

    - 给了 `material_id` → 从 `pm_material` 带出快照，`item_type=MATERIAL`；
    - 给了 `work_item_id` → 从 `pm_work_item` 带出快照，`item_type=WORK`；
    - 都没给（纯手动）→ 直接用 `name` / `spec` / `brand` / `unit` / `qty` / `unit_price`，
      `item_type` 可空（待确认）。
    """

    item_type: str | None = Field(None, description='类型（MATERIAL / WORK；空=待确认）')
    material_id: int | None = Field(None, description='材料 ID')
    work_item_id: int | None = Field(None, description='工作量项 ID')
    name: str | None = Field(None, description='名称')
    spec: str | None = Field(None, description='规格')
    brand: str | None = Field(None, description='品牌')
    unit: str | None = Field(None, description='单位')
    qty: Decimal | None = Field(None, description='数量')
    material_unit_price: Decimal | None = Field(None, description='材料单价')
    labor_unit_price: Decimal | None = Field(None, description='人工单价')
    unit_price: Decimal | None = Field(None, description='单价（综合价，后端按两列重算）')


class DeletePmQuoteItemParam(SchemaBase):
    """软删明细行（`pks` = 行 ID 列表）。"""

    pks: list[int] = Field(description='报价行 ID 列表')


class SendPmQuoteParam(SchemaBase):
    """报出单发送（邮件带 xlsx 附件）。收件人可空（不传则取往来单位默认收件人）。"""

    to_addrs: list[str] | None = Field(None, description='收件人（可空）')
    cc_addrs: list[str] | None = Field(None, description='抄送（可空）')
