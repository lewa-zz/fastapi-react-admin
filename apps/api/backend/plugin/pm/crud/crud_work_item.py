"""工作量项的数据操作类。"""

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.security.data_scope import DataScopedCRUD
from backend.plugin.pm.model.quote import PmWorkItem
from backend.plugin.pm.schema.work_item import CreatePmWorkItemParam, UpdatePmWorkItemParam
from backend.utils.timezone import timezone


class CRUDPmWorkItem(DataScopedCRUD[PmWorkItem]):
    """工作量主数据的数据操作类。"""

    #: 项目级共享主数据，没有部门 / 归属人维度（同 `CRUDPmMaterial`）
    data_scope_enabled = False

    async def get(self, db: AsyncSession, pk: int) -> PmWorkItem | None:
        return await self.select_model(db, pk, deleted=0)

    async def get_by_code(self, db: AsyncSession, code: str) -> PmWorkItem | None:
        return await db.scalar(select(PmWorkItem).where(PmWorkItem.code == code, PmWorkItem.deleted == 0))

    async def get_select(
        self,
        *,
        dc: str | None = None,
        discipline: str | None = None,
        active: bool | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> Select:
        filters: dict = {'deleted': 0}
        if dc is not None:
            filters['dc'] = dc
        if discipline is not None:
            filters['discipline'] = discipline
        if active is not None:
            filters['active'] = active
        stmt = await self.select_order(order_by, order, **filters)
        if search is not None:
            pattern = f'%{search}%'
            stmt = stmt.where(
                PmWorkItem.code.ilike(pattern)
                | PmWorkItem.name_cn.ilike(pattern)
                | PmWorkItem.name_en.ilike(pattern)
                | PmWorkItem.discipline.ilike(pattern)
            )
        return stmt

    async def create(self, db: AsyncSession, obj: CreatePmWorkItemParam) -> PmWorkItem:
        return await self.create_model(db, obj, flush=True)

    async def update(self, db: AsyncSession, pk: int, obj: UpdatePmWorkItemParam) -> int:
        data = obj.model_dump(exclude_unset=True)
        return await self.update_model_by_column(db, data, id=pk, deleted=0)

    async def delete(self, db: AsyncSession, pks: list[int]) -> int:
        return await self.delete_model_by_column(
            db,
            allow_multiple=True,
            logical_deletion=True,
            deleted_flag_column='deleted',
            deleted_flag_value=self.model.id,
            deleted_at_column='deleted_time',
            deleted_at_factory=timezone.now(),
            id__in=pks,
            deleted=0,
        )


pm_work_item_dao: CRUDPmWorkItem = CRUDPmWorkItem(PmWorkItem)
