from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.security.data_scope import DataScopedCRUD
from backend.plugin.pm.model.si import PmSi, PmSiFile
from backend.plugin.pm.schema.si import CreatePmSiParam, UpdatePmSiParam
from backend.utils.timezone import timezone


class CRUDPmSi(DataScopedCRUD[PmSi]):
    """SI 指令单的数据操作类。"""

    #: 显式豁免数据权限 —— SI 是项目级单据，表里没有部门 / 归属人维度（同 `CRUDPmMaterial`）。
    data_scope_enabled = False

    async def get(self, db: AsyncSession, pk: int) -> PmSi | None:
        return await self.select_model(db, pk, deleted=0)

    async def get_select(
        self,
        *,
        dc: str | None = None,
        pack: str | None = None,
        status: str | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> Select:
        filters: dict = {'deleted': 0}
        if dc is not None:
            filters['dc'] = dc
        if pack is not None:
            filters['pack'] = pack
        if status is not None:
            filters['status'] = status
        # SQL Server 的 OFFSET/FETCH 强制要求 ORDER BY，排序写在 CRUD 里（同 crud_material）
        stmt = await self.select_order(order_by, order, **filters)
        if search is not None:
            pattern = f'%{search}%'
            stmt = stmt.where(
                (PmSi.si_no.ilike(pattern)) | (PmSi.title.ilike(pattern)) | (PmSi.issued_by.ilike(pattern))
            )
        return stmt

    async def create(self, db: AsyncSession, obj: CreatePmSiParam) -> PmSi:
        return await self.create_model(db, obj, flush=True)

    async def update(self, db: AsyncSession, pk: int, obj: UpdatePmSiParam) -> int:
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


class CRUDPmSiFile(DataScopedCRUD[PmSiFile]):
    """SI 附件的数据操作类（只读 + 追加，不通过界面删除单条）。"""

    data_scope_enabled = False

    def get_select(self, *, si_id: int) -> Select:
        return select(PmSiFile).where(PmSiFile.si_id == si_id, PmSiFile.deleted == 0).order_by(PmSiFile.id.asc())

    async def list_by_si(self, db: AsyncSession, si_id: int) -> list[PmSiFile]:
        stmt = self.get_select(si_id=si_id)
        return list((await db.scalars(stmt)).all())


pm_si_dao: CRUDPmSi = CRUDPmSi(PmSi)
pm_si_file_dao: CRUDPmSiFile = CRUDPmSiFile(PmSiFile)
