"""工单审批流的业务接入（WorkflowBizHandler）。

演示「业务审批」的完整协议：工单数据在业务表 `example_work_order`，流程实例只记
审批走到哪；`on_finished` 在流程到终态时把结果写回工单 `status`。

现在 `on_finished` 只更新状态 + print（占位），以后在这里发通知 / 派单。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from sqlalchemy import select

from backend.plugin.example_workorder.flow import WORKORDER_BIZ_TYPE
from backend.plugin.example_workorder.model.work_order import WorkOrder, WorkOrderStatus
from backend.plugin.workflow.enums import Action, InstanceStatus
from backend.plugin.workflow.handler import BizSnapshot, FinishEvent, register_handler

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


class WorkOrderHandler:
    """工单审批：业务表在 `example_work_order`，这里只挂「开始 / 结束」两个钩子。"""

    biz_type: ClassVar[str] = WORKORDER_BIZ_TYPE
    #: 节点 `actions` 为 null 时继承的可选动作（必备的同意 / 驳回不在里面）
    default_actions: ClassVar[frozenset[Action]] = frozenset({
        Action.transfer,
        Action.cc,
        Action.send_back,
        Action.add_sign,
    })

    async def snapshot(self, db: AsyncSession, biz_id: int | None, form_data: dict[str, Any]) -> BizSnapshot:
        # 标题用工单标题，让审批中心列表可读；业务审批没有表单，条件变量为空
        title = ''
        if biz_id is not None:
            wo = await db.scalar(select(WorkOrder).where(WorkOrder.id == biz_id))
            title = wo.title if wo else ''
        return BizSnapshot(title=title, variables={})

    async def assert_start_allowed(self, db: AsyncSession, biz_id: int | None, user_id: int) -> None:
        return None

    async def assert_view_allowed(self, db: AsyncSession, biz_id: int | None, user_id: int) -> None:
        return None

    async def on_finished(self, db: AsyncSession, biz_id: int | None, event: FinishEvent) -> None:
        # 流程到终态时把结果写回工单。biz_id 就是发起时传的工单 ID
        if biz_id is None:
            return
        wo = await db.scalar(select(WorkOrder).where(WorkOrder.id == biz_id))
        if wo is None:
            return
        if event.status == InstanceStatus.approved:
            wo.status = WorkOrderStatus.approved
        elif event.status == InstanceStatus.rejected:
            wo.status = WorkOrderStatus.rejected
        # 🔴 只改业务状态；副作用（通知、派单）放提交后。这里 print 是演示占位
        print(f'work order done: id={biz_id} status={wo.status}')


register_handler(WorkOrderHandler())
