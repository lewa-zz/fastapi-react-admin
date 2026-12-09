"""工作量主数据服务：CRUD（code 唯一，撞了 409；code 创建后不可改）。"""

from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import paging_data
from backend.plugin.pm.crud.crud_work_item import pm_work_item_dao
from backend.plugin.pm.model.quote import PmWorkItem
from backend.plugin.pm.schema.work_item import CreatePmWorkItemParam, GetPmWorkItemDetail, UpdatePmWorkItemParam


class PmWorkItemService:
    @staticmethod
    async def _get(db: AsyncSession, pk: int) -> PmWorkItem:
        item = await pm_work_item_dao.get(db, pk)
        if not item:
            raise errors.NotFoundError(msg=t('error.pm.work_item_not_found', pk=pk))
        return item

    async def get_work_item(self, db: AsyncSession, pk: int) -> GetPmWorkItemDetail:
        return GetPmWorkItemDetail.model_validate(await self._get(db, pk))

    async def get_work_item_list(
        self,
        db: AsyncSession,
        *,
        dc: str | None = None,
        discipline: str | None = None,
        active: bool | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> dict:
        stmt = await pm_work_item_dao.get_select(
            dc=dc, discipline=discipline, active=active, search=search, order_by=order_by, order=order
        )
        return await paging_data(db, stmt)

    async def create_work_item(self, db: AsyncSession, obj: CreatePmWorkItemParam) -> PmWorkItem:
        if obj.code:
            existing = await pm_work_item_dao.get_by_code(db, obj.code)
            if existing:
                raise errors.ConflictError(msg=t('error.pm.work_item_code_exists', code=obj.code))
        return await pm_work_item_dao.create(db, obj)

    async def update_work_item(self, db: AsyncSession, pk: int, obj: UpdatePmWorkItemParam) -> int:
        await self._get(db, pk)
        return await pm_work_item_dao.update(db, pk, obj)

    async def delete_work_items(self, db: AsyncSession, pks: list[int]) -> int:
        return await pm_work_item_dao.delete(db, pks)


pm_work_item_service: PmWorkItemService = PmWorkItemService()
