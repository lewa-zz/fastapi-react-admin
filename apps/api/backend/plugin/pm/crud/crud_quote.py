"""报价单 / 报价行的数据操作类。"""

from sqlalchemy import Select, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.security.data_scope import DataScopedCRUD
from backend.plugin.pm.model.quote import PmQuote, PmQuoteItem
from backend.plugin.pm.schema.quote import CreatePmQuoteParam, UpdatePmQuoteParam
from backend.utils.timezone import timezone


class CRUDPmQuote(DataScopedCRUD[PmQuote]):
    """报价单的数据操作类。"""

    #: 显式豁免数据权限 —— 报价是项目级单据，表里没有部门 / 归属人维度（同 `CRUDPmSi`）。
    data_scope_enabled = False

    async def get(self, db: AsyncSession, pk: int) -> PmQuote | None:
        return await self.select_model(db, pk, deleted=0)

    async def get_select(
        self,
        *,
        direction: str | None = None,
        dc: str | None = None,
        pack: str | None = None,
        status: str | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> Select:
        filters: dict = {'deleted': 0}
        if direction is not None:
            filters['direction'] = direction
        if dc is not None:
            filters['dc'] = dc
        if pack is not None:
            filters['pack'] = pack
        if status is not None:
            filters['status'] = status
        # SQL Server 的 OFFSET/FETCH 强制要求 ORDER BY，排序写在 CRUD 里（同 crud_si）
        stmt = await self.select_order(order_by, order, **filters)
        if search is not None:
            pattern = f'%{search}%'
            stmt = stmt.where(
                (PmQuote.quote_no.ilike(pattern)) | (PmQuote.in_no.ilike(pattern)) | (PmQuote.remark.ilike(pattern))
            )
        return stmt

    async def create(self, db: AsyncSession, obj: CreatePmQuoteParam) -> PmQuote:
        return await self.create_model(db, obj, flush=True)

    async def update(self, db: AsyncSession, pk: int, obj: UpdatePmQuoteParam) -> int:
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


class CRUDPmQuoteItem(DataScopedCRUD[PmQuoteItem]):
    """报价行的数据操作类（只读 + 由确认服务整批重写，无独立 CRUD 入口）。"""

    data_scope_enabled = False

    def get_select(self, *, quote_id: int) -> Select:
        return (
            select(PmQuoteItem)
            .where(PmQuoteItem.quote_id == quote_id, PmQuoteItem.deleted == 0)
            .order_by(PmQuoteItem.line_no.asc(), PmQuoteItem.id.asc())
        )

    async def list_by_quote(self, db: AsyncSession, quote_id: int) -> list[PmQuoteItem]:
        stmt = self.get_select(quote_id=quote_id)
        return list((await db.scalars(stmt)).all())

    async def delete_by_quote(self, db: AsyncSession, quote_id: int) -> None:
        """硬删本单已有的行（确认重写前清场，幂等）。"""
        await db.execute(delete(PmQuoteItem).where(PmQuoteItem.quote_id == quote_id, PmQuoteItem.deleted == 0))


pm_quote_dao: CRUDPmQuote = CRUDPmQuote(PmQuote)
pm_quote_item_dao: CRUDPmQuoteItem = CRUDPmQuoteItem(PmQuoteItem)
