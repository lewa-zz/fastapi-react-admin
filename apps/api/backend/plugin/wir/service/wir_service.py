from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.admin.model import User
from backend.app.admin.service.file_service import file_service
from backend.common.after_commit import run_after_commit
from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import paging_data
from backend.plugin.wir.crud.crud_wir import wir_record_dao, wir_type_dao
from backend.plugin.wir.handler import WIR_BIZ_TYPE, WIR_CODE
from backend.plugin.wir.model.wir import DOC_STATUS_SETTLED, WirRecord, WirType
from backend.plugin.wir.schema.wir import (
    CreateWirRecordParam,
    CreateWirTypeParam,
    DeleteWirRecordParam,
    GetWirRecordDetail,
    GetWirTypeDetail,
    UpdateWirRecordParam,
    UpdateWirTypeParam,
)
from backend.plugin.workflow.enums import InstanceStatus
from backend.plugin.workflow.model.workflow import WfInstance
from backend.plugin.workflow.service.runtime_service import Actor, start_for_biz
from backend.utils.timezone import timezone


async def _with_type_names(db: AsyncSession, items: list[dict]) -> list[dict]:
    """给分页结果补上 `type_cn` / `type_en`（列表只 join 一次，不按行 N+1）

    `paging_data()` 的 items 是 dict（见 `backend/alembic/AGENTS.md`），直接往里面塞键即可。
    """
    type_ids = {item['type_id'] for item in items if item.get('type_id') is not None}
    if not type_ids:
        return items
    rows = (await db.scalars(select(WirType).where(WirType.id.in_(type_ids), WirType.deleted == 0))).all()
    type_map = {row.id: row for row in rows}
    for item in items:
        wir_type = type_map.get(item.get('type_id'))
        item['type_cn'] = wir_type.type_cn if wir_type else None
        item['type_en'] = wir_type.type_en if wir_type else None
    return items


class WirService:
    # ── WirType ──────────────────────────────────────────────────────────────────

    @staticmethod
    async def get_type_list(db: AsyncSession) -> list[GetWirTypeDetail]:
        stmt = await wir_type_dao.get_select()
        result = await db.execute(stmt)
        rows = result.scalars().all()
        return [GetWirTypeDetail.model_validate(row) for row in rows]

    @staticmethod
    async def create_type(db: AsyncSession, obj: CreateWirTypeParam) -> WirType:
        existing = await wir_type_dao.get_by_name(db, obj.type_cn)
        if existing:
            raise errors.ConflictError(msg=t('error.wir.type_exists', type_cn=obj.type_cn))
        return await wir_type_dao.create(db, obj)

    @staticmethod
    async def update_type(db: AsyncSession, pk: int, obj: UpdateWirTypeParam) -> int:
        wir_type = await wir_type_dao.get(db, pk)
        if not wir_type:
            raise errors.NotFoundError(msg=t('error.wir.type_not_found', pk=pk))
        if obj.type_cn and obj.type_cn != wir_type.type_cn:
            existing = await wir_type_dao.get_by_name(db, obj.type_cn)
            if existing:
                raise errors.ConflictError(msg=t('error.wir.type_exists', type_cn=obj.type_cn))
        return await wir_type_dao.update(db, pk, obj)

    @staticmethod
    async def delete_type(db: AsyncSession, pk: int) -> int:
        wir_type = await wir_type_dao.get(db, pk)
        if not wir_type:
            raise errors.NotFoundError(msg=t('error.wir.type_not_found', pk=pk))
        referenced = await db.scalar(
            select(func.count()).select_from(WirRecord).where(WirRecord.type_id == pk, WirRecord.deleted == 0)
        )
        if referenced:
            raise errors.ConflictError(msg=t('error.wir.type_in_use', type_cn=wir_type.type_cn, count=referenced))
        return await wir_type_dao.delete(db, pk)

    # ── WirRecord ────────────────────────────────────────────────────────────────

    async def get_record(self, db: AsyncSession, pk: int) -> GetWirRecordDetail:
        record = await wir_record_dao.get(db, pk)
        if not record:
            raise errors.NotFoundError(msg=t('error.wir.record_not_found', pk=pk))
        detail = GetWirRecordDetail.model_validate(record)
        if record.type_id is not None:
            wir_type = await wir_type_dao.get(db, record.type_id)
            if wir_type:
                detail.type_cn = wir_type.type_cn
                detail.type_en = wir_type.type_en
        return detail

    async def get_record_list(
        self,
        db: AsyncSession,
        dc: str | None = None,
        discipline: str | None = None,
        doc_status: str | None = None,
        type_id: int | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> dict:
        stmt = await wir_record_dao.get_select(
            dc=dc,
            discipline=discipline,
            doc_status=doc_status,
            type_id=type_id,
            search=search,
            order_by=order_by,
            order=order,
        )
        page_data = await paging_data(db, stmt)
        page_data['items'] = await _with_type_names(db, page_data['items'])
        return page_data

    async def create_record(self, db: AsyncSession, obj: CreateWirRecordParam) -> WirRecord:
        if obj.tml_no:
            existing = await wir_record_dao.get_by_tml_no(db, obj.tml_no)
            if existing:
                raise errors.ConflictError(msg=t('error.wir.tml_no_exists', tml_no=obj.tml_no))
        return await wir_record_dao.create(db, obj)

    async def update_record(self, db: AsyncSession, pk: int, obj: UpdateWirRecordParam) -> int:
        record = await wir_record_dao.get(db, pk)
        if not record:
            raise errors.NotFoundError(msg=t('error.wir.record_not_found', pk=pk))
        if obj.tml_no and obj.tml_no != record.tml_no:
            existing = await wir_record_dao.get_by_tml_no(db, obj.tml_no)
            if existing:
                raise errors.ConflictError(msg=t('error.wir.tml_no_exists', tml_no=obj.tml_no))
        return await wir_record_dao.update(db, pk, obj)

    async def delete_records(self, db: AsyncSession, obj: DeleteWirRecordParam) -> int:
        return await wir_record_dao.delete(db, obj.pks)

    # ── 统计 / 审批 ──────────────────────────────────────────────────────────────

    @staticmethod
    async def get_stats(db: AsyncSession) -> dict:
        """台账统计：总数 / 已批复（approved + approved as noted）/ 审批中（在途业务审批实例）。"""
        base = select(WirRecord).where(WirRecord.deleted == 0)
        total = await db.scalar(select(func.count()).select_from(base.subquery()))
        approved = await db.scalar(
            select(func.count())
            .select_from(WirRecord)
            .where(WirRecord.doc_status.in_(DOC_STATUS_SETTLED), WirRecord.deleted == 0)
        )
        in_flow = await db.scalar(
            select(func.count(func.distinct(WfInstance.biz_id)))
            .join(WirRecord, WirRecord.id == WfInstance.biz_id)
            .where(
                WfInstance.biz_type == WIR_BIZ_TYPE,
                WfInstance.status == InstanceStatus.running.value,
                WirRecord.deleted == 0,
            )
        )
        return {'total': total or 0, 'approved': approved or 0, 'in_flow': in_flow or 0}

    @staticmethod
    async def start_flow(db: AsyncSession, pk: int, file: UploadFile, user: User) -> WfInstance:
        """发起业务流程：上传待审核 PDF、建审批实例、记 DRT 提交日期（同一事务，起不来整单回滚）。"""
        record = await wir_record_dao.get(db, pk)
        if not record:
            raise errors.NotFoundError(msg=t('error.wir.record_not_found', pk=pk))
        # 上传待审核 PDF（本人上传，进审批表单的 f_doc_pdf 字段）
        stored = await file_service.upload(db=db, file=file, user_id=user.id)
        actor = Actor.from_user(user)
        inst, effects = await start_for_biz(
            db, code=WIR_CODE, biz_id=pk, actor=actor, form_data={'f_doc_pdf': [str(stored.id)]}
        )
        record.drt_submitted = timezone.now()
        for i, eff in enumerate(effects):
            run_after_commit(db, f'wir:{pk}:{i}', eff)
        return inst


wir_service = WirService()
