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
    status: str = Field(description='状态')
    currency: str = Field(description='币种')
    total_amount: Decimal | None = Field(None, description='汇总金额')
    confirmed_by: str | None = Field(None, description='确认人')
    confirmed_at: datetime | None = Field(None, description='确认时间')
    sent_at: datetime | None = Field(None, description='发送时间')
    remark: str | None = Field(None, description='备注')
    created_time: datetime = Field(description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')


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
    unit_price: Decimal | None = Field(None, description='单价')
    amount: Decimal | None = Field(None, description='金额')
    merge_note: str | None = Field(None, description='合并说明')
    in_price_snapshot: Decimal | None = Field(None, description='报入价（快照）')
    price_changed: bool = Field(description='是否手工调价')
    match_state: str | None = Field(None, description='匹配状态')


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
    """确认落库请求：前端传回最终行（已经逐行确认 / 改价 / 指定段）。"""

    currency: str = Field('RMB', description='币种')
    lines: list[QuoteLineSchema] = Field(description='最终行列表')
