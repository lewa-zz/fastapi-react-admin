from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import paging_data
from backend.plugin.materials.crud.crud_material import pm_material_dao
from backend.plugin.materials.crud.crud_price_history import pm_price_history_dao
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.schema.material import (
    CreatePmMaterialParam,
    DeletePmMaterialParam,
    GetPmMaterialDetail,
    UpdatePmMaterialParam,
)
from backend.plugin.materials.schema.price_history import GetPmPriceHistoryDetail
from backend.plugin.materials.service.price_service import IN_PRICE, price_service


class PmService:
    # ── PmMaterial ───────────────────────────────────────────────────────────────

    @staticmethod
    async def get_material(db: AsyncSession, pk: int) -> GetPmMaterialDetail:
        material = await pm_material_dao.get(db, pk)
        if not material:
            raise errors.NotFoundError(msg=t('error.pm.material_not_found', pk=pk))
        return GetPmMaterialDetail.model_validate(material)

    async def get_material_list(
        self,
        db: AsyncSession,
        *,
        kind: str | None = None,
        category: str | None = None,
        brand: str | None = None,
        active: bool | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> dict:
        stmt = await pm_material_dao.get_select(
            kind=kind,
            category=category,
            brand=brand,
            active=active,
            search=search,
            order_by=order_by,
            order=order,
        )
        return await paging_data(db, stmt)

    async def create_material(self, db: AsyncSession, obj: CreatePmMaterialParam) -> PmMaterial:
        # `source_id` 是导入幂等键：同一份材料表导两次不该多一行。
        # 手工新增可以不传（可空），但传了就必须唯一 —— 撞了报 409 而不是 500
        if obj.source_id is not None:
            existing = await pm_material_dao.get_by_source_id(db, obj.source_id)
            if existing:
                raise errors.ConflictError(msg=t('error.pm.source_id_exists', source_id=obj.source_id))
        return await pm_material_dao.create(db, obj)

    async def update_material(
        self,
        db: AsyncSession,
        pk: int,
        obj: UpdatePmMaterialParam,
        *,
        operator_id: int | None = None,
        operator_name: str | None = None,
    ) -> int:
        material = await pm_material_dao.get(db, pk)
        if not material:
            raise errors.NotFoundError(msg=t('error.pm.material_not_found', pk=pk))
        if obj.source_id is not None and obj.source_id != material.source_id:
            existing = await pm_material_dao.get_by_source_id(db, obj.source_id)
            if existing:
                raise errors.ConflictError(msg=t('error.pm.source_id_exists', source_id=obj.source_id))
        # 改价留痕：`in_price` 变了就追加一条 `pm_price_history` 并同步 `price_source`。
        # 手工编辑（这个接口）来源固定为 MANUAL、无单号；M4 报价确认会走同一服务传 QUOTE + 单号
        if obj.in_price is not None and obj.in_price != material.in_price:
            await price_service.apply_price_change(
                db,
                material=material,
                field=IN_PRICE,
                new_value=obj.in_price,
                source_type='MANUAL',
                operator_id=operator_id,
                operator_name=operator_name,
            )
        return await pm_material_dao.update(db, pk, obj)

    async def get_price_history(self, db: AsyncSession, pk: int) -> list[GetPmPriceHistoryDetail]:
        """按材料查价格变动历史（时间序，只读）。"""
        material = await pm_material_dao.get(db, pk)
        if not material:
            raise errors.NotFoundError(msg=t('error.pm.material_not_found', pk=pk))
        stmt = pm_price_history_dao.get_select(material_id=pk)
        rows = list((await db.scalars(stmt)).all())
        return [GetPmPriceHistoryDetail.model_validate(row) for row in rows]

    async def delete_materials(self, db: AsyncSession, obj: DeletePmMaterialParam) -> int:
        return await pm_material_dao.delete(db, obj.pks)


pm_service = PmService()
