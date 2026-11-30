from datetime import datetime

from pydantic import ConfigDict, Field

from backend.common.schema import ColumnLengthChecked, SchemaBase
from backend.plugin.example_workorder.model.work_order import WorkOrder


class CreateWorkOrderParam(ColumnLengthChecked, SchemaBase):
    """创建工单（并发起审批）。`status` 不在入参里 —— 由流程结束回调驱动。"""

    __sa_model__ = WorkOrder

    title: str = Field(description='工单标题')
    description: str | None = Field(None, description='工单描述')
    priority: str = Field('medium', description='优先级（high/medium/low）')


class GetWorkOrderDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='工单 ID')
    title: str = Field(description='工单标题')
    description: str | None = Field(None, description='工单描述')
    priority: str = Field('medium', description='优先级（high/medium/low）')
    status: str = Field(description='审批状态（pending/approved/rejected）')
    instance_id: int | None = Field(None, description='审批实例 ID')
    created_time: datetime = Field(description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')
