from sqlalchemy import Select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.security.data_scope import DataScopedCRUD
from backend.plugin.example_workorder.model.work_order import WorkOrder
from backend.plugin.example_workorder.schema.work_order import CreateWorkOrderParam


class CRUDWorkOrder(DataScopedCRUD[WorkOrder]):
    #: 显式豁免数据权限 —— 示例工单没有部门 / 归属人维度（同 `CRUDWirRecord`）。
    data_scope_enabled = False

    async def get(self, db: AsyncSession, pk: int) -> WorkOrder | None:
        return await self.select_model(db, pk, deleted=0)

    async def get_select(self, order_by: str = 'id', order: str = 'desc') -> Select:
        # SQL Server 的 OFFSET/FETCH 强制要求 ORDER BY，排序写在 CRUD 里而不是接口层
        return await self.select_order(order_by, order, deleted=0)

    async def create(self, db: AsyncSession, obj: CreateWorkOrderParam) -> WorkOrder:
        # flush=True 拿到雪花 ID，紧接着用它做 start_for_biz 的 biz_id
        return await self.create_model(db, obj, flush=True)


work_order_dao = CRUDWorkOrder(WorkOrder)
