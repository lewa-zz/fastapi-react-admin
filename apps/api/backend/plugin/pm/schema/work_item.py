"""工作量项（pm_work_item）的请求 / 响应模型。

- `code`（WK-001）创建后**不可改**：Update DTO 里没有这个字段（同 `pm_material.code` / `dept.code`）。
- 数量 / 价格全 nullable（还没报过价），其余 `dc` / `discipline` / `name_cn` 必填。
"""

from datetime import datetime
from decimal import Decimal

from pydantic import ConfigDict, Field

from backend.common.schema import ColumnLengthChecked, SchemaBase
from backend.plugin.pm.model.quote import PmWorkItem


class CreatePmWorkItemParam(ColumnLengthChecked, SchemaBase):
    __sa_model__ = PmWorkItem

    code: str = Field(description='工作量项编号（WK-001，唯一，创建后不可改）')
    name_cn: str = Field(description='中文名')
    dc: str | None = Field(None, description='数据中心代号（DC1–DC5）')
    discipline: str | None = Field(None, description='专业（电气 / 给排水 / 弱电…）')
    name_en: str | None = Field(None, description='英文名')
    unit: str | None = Field(None, description='单位')
    qty: Decimal | None = Field(None, description='数量')
    in_price: Decimal | None = Field(None, description='报入价')
    out_price: Decimal | None = Field(None, description='报出价')
    remark: str | None = Field(None, description='备注')
    active: bool = Field(True, description='是否启用')


class UpdatePmWorkItemParam(ColumnLengthChecked, SchemaBase):
    __sa_model__ = PmWorkItem

    # 🔴 无 code —— 编号创建后不可改（T4 同口径）
    dc: str | None = Field(None, description='数据中心代号')
    discipline: str | None = Field(None, description='专业')
    name_cn: str | None = Field(None, description='中文名')
    name_en: str | None = Field(None, description='英文名')
    unit: str | None = Field(None, description='单位')
    qty: Decimal | None = Field(None, description='数量')
    in_price: Decimal | None = Field(None, description='报入价')
    out_price: Decimal | None = Field(None, description='报出价')
    remark: str | None = Field(None, description='备注')
    active: bool | None = Field(None, description='是否启用')


class DeletePmWorkItemParam(SchemaBase):
    pks: list[int] = Field(description='工作量项 ID 列表')


class GetPmWorkItemDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='工作量项 ID')
    code: str = Field(description='工作量项编号（WK-001）')
    name_cn: str = Field(description='中文名')
    dc: str | None = Field(None, description='数据中心代号')
    discipline: str | None = Field(None, description='专业')
    name_en: str | None = Field(None, description='英文名')
    unit: str | None = Field(None, description='单位')
    qty: Decimal | None = Field(None, description='数量')
    in_price: Decimal | None = Field(None, description='报入价')
    out_price: Decimal | None = Field(None, description='报出价')
    remark: str | None = Field(None, description='备注')
    active: bool = Field(description='是否启用')
    created_time: datetime = Field(description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')
