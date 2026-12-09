"""往来单位服务：CRUD（名称唯一，撞了 409）。"""

from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import paging_data
from backend.plugin.pm.crud.crud_party import pm_party_dao
from backend.plugin.pm.model import PmParty
from backend.plugin.pm.schema.party import CreatePmPartyParam, GetPmPartyDetail, UpdatePmPartyParam


class PmPartyService:
    @staticmethod
    async def _get(db: AsyncSession, pk: int) -> PmParty:
        party = await pm_party_dao.get(db, pk)
        if not party:
            raise errors.NotFoundError(msg=t('error.pm.party_not_found', pk=pk))
        return party

    async def get_party(self, db: AsyncSession, pk: int) -> GetPmPartyDetail:
        return GetPmPartyDetail.model_validate(await self._get(db, pk))

    async def get_party_list(
        self,
        db: AsyncSession,
        *,
        role: str | None = None,
        active: bool | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> dict:
        stmt = await pm_party_dao.get_select(role=role, active=active, search=search, order_by=order_by, order=order)
        return await paging_data(db, stmt)

    async def create_party(self, db: AsyncSession, obj: CreatePmPartyParam) -> PmParty:
        existing = await pm_party_dao.get_by_name(db, obj.name)
        if existing:
            raise errors.ConflictError(msg=t('error.pm.party_name_exists', name=obj.name))
        return await pm_party_dao.create(db, obj)

    async def update_party(self, db: AsyncSession, pk: int, obj: UpdatePmPartyParam) -> int:
        party = await self._get(db, pk)
        if obj.name is not None and obj.name != party.name:
            existing = await pm_party_dao.get_by_name(db, obj.name)
            if existing:
                raise errors.ConflictError(msg=t('error.pm.party_name_exists', name=obj.name))
        return await pm_party_dao.update(db, pk, obj)

    async def delete_parties(self, db: AsyncSession, pks: list[int]) -> int:
        return await pm_party_dao.delete(db, pks)


pm_party_service: PmPartyService = PmPartyService()
