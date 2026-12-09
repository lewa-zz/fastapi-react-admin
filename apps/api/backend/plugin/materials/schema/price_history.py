from datetime import datetime
from decimal import Decimal

from pydantic import ConfigDict, Field

from backend.common.schema import SchemaBase


class GetPmPriceHistoryDetail(SchemaBase):
    """价格变动历史行（材料详情的「价格变动」Tab 用）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='历史 ID')
    material_id: int = Field(description='材料 ID')
    material_code: str | None = Field(None, description='材料编号（快照）')
    field: str = Field(description='价格字段')
    old_value: Decimal | None = Field(None, description='改前价格')
    new_value: Decimal | None = Field(None, description='改后价格')
    source_type: str = Field(description='来源类型')
    source_no: str | None = Field(None, description='来源单号')
    source_id: int | None = Field(None, description='来源行 ID')
    dc: str | None = Field(None, description='数据中心代号')
    operator_id: int | None = Field(None, description='操作人 ID')
    operator_name: str | None = Field(None, description='操作人姓名')
    remark: str | None = Field(None, description='备注')
    created_time: datetime = Field(description='创建时间')
