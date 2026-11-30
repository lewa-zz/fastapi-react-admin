from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.after_commit import run_after_commit
from backend.common.exception import errors
from backend.common.pagination import paging_data
from backend.plugin.example_workorder.crud.crud_work_order import work_order_dao
from backend.plugin.example_workorder.flow import WORKORDER_CODE
from backend.plugin.example_workorder.model.work_order import WorkOrder
from backend.plugin.example_workorder.schema.work_order import CreateWorkOrderParam, GetWorkOrderDetail
from backend.plugin.workflow.service.runtime_service import Actor, start_for_biz


class WorkOrderService:
    async def get_list(self, db: AsyncSession, order_by: str = 'id', order: str = 'desc') -> dict:
        stmt = await work_order_dao.get_select(order_by=order_by, order=order)
        return await paging_data(db, stmt)

    async def get(self, db: AsyncSession, pk: int) -> GetWorkOrderDetail:
        wo = await work_order_dao.get(db, pk)
        if not wo:
            # 示例用中文原文；生产插件要过 i18n（`t('error.workorder.not_found', pk=pk)`）
            raise errors.NotFoundError(msg='工单不存在')
        return GetWorkOrderDetail.model_validate(wo)

    async def create_and_start(self, db: AsyncSession, obj: CreateWorkOrderParam, actor: Actor) -> WorkOrder:
        """建工单 + 发起审批（同一个事务，流程起不来就整单回滚）。"""
        # 1. 建工单（flush 拿雪花 ID，作为审批实例的 biz_id）
        wo = await work_order_dao.create(db, obj)
        # 2. 发起审批：业务自己的事务里调，biz_id 指向工单
        inst, effects = await start_for_biz(db, code=WORKORDER_CODE, biz_id=wo.id, actor=actor)
        # 回填实例 ID，工单据此反查审批进度
        wo.instance_id = inst.id
        # 3. 提交后跑推送（socket 待办角标等）。start_for_biz 不自己提交，由业务事务提交
        for i, eff in enumerate(effects):
            run_after_commit(db, f'workorder:{wo.id}:{i}', eff)
        return wo


work_order_service = WorkOrderService()
