from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.security.data_scope import DataScopedCRUD
from backend.plugin.pm.model.mail_log import PmMailLog
from backend.plugin.pm.model.party import PmParty
from backend.plugin.pm.schema.party import CreatePmPartyParam, UpdatePmPartyParam
from backend.utils.timezone import timezone


class CRUDPmParty(DataScopedCRUD[PmParty]):
    """往来单位的数据操作类。"""

    #: 项目级共享主数据，没有部门 / 归属人维度（同 `CRUDPmMaterial`）
    data_scope_enabled = False

    async def get(self, db: AsyncSession, pk: int) -> PmParty | None:
        return await self.select_model(db, pk, deleted=0)

    async def get_by_name(self, db: AsyncSession, name: str) -> PmParty | None:
        return await db.scalar(select(PmParty).where(PmParty.name == name, PmParty.deleted == 0))

    async def get_select(
        self,
        *,
        role: str | None = None,
        active: bool | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> Select:
        filters: dict = {'deleted': 0}
        if role is not None:
            filters['role'] = role
        if active is not None:
            filters['active'] = active
        stmt = await self.select_order(order_by, order, **filters)
        if search is not None:
            pattern = f'%{search}%'
            stmt = stmt.where(PmParty.name.ilike(pattern) | PmParty.contact.ilike(pattern))
        return stmt

    async def create(self, db: AsyncSession, obj: CreatePmPartyParam) -> PmParty:
        return await self.create_model(db, obj, flush=True)

    async def update(self, db: AsyncSession, pk: int, obj: UpdatePmPartyParam) -> int:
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


class CRUDPmMailLog(DataScopedCRUD[PmMailLog]):
    """邮件日志的数据操作类（append-only，只读列表）。"""

    data_scope_enabled = False

    async def get_select(
        self,
        *,
        biz_type: str | None = None,
        biz_id: int | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> Select:
        filters: dict = {'deleted': 0}
        if biz_type is not None:
            filters['biz_type'] = biz_type
        if biz_id is not None:
            filters['biz_id'] = biz_id
        stmt = await self.select_order(order_by, order, **filters)
        return stmt

    async def list_by_biz(self, db: AsyncSession, biz_type: str, biz_id: int) -> list[PmMailLog]:
        stmt = select(PmMailLog).where(
            PmMailLog.biz_type == biz_type, PmMailLog.biz_id == biz_id, PmMailLog.deleted == 0
        )
        return list((await db.scalars(stmt)).all())


pm_party_dao: CRUDPmParty = CRUDPmParty(PmParty)
pm_mail_log_dao: CRUDPmMailLog = CRUDPmMailLog(PmMailLog)
