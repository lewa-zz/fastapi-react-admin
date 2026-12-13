from typing import Any

from fastapi import UploadFile
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.admin.model import User
from backend.app.admin.service.file_service import file_service
from backend.common.after_commit import run_after_commit
from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import paging_data
from backend.plugin.wir.crud.crud_wir import wir_record_dao, wir_type_dao
from backend.plugin.wir.handler import WIR_BIZ_TYPE, WIR_CODE
from backend.plugin.wir.model.wir import DOC_STATUS_RUNNING, DOC_STATUS_SETTLED, WirRecord, WirType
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


#: 台账行上透出的「最新一轮审批实例」字段 —— 没走过审批的行这 5 个键都在、值全为 None
#: （键在、值为 None 而不是缺键：前端按 `flow_status ?? '—'` 渲染，缺键在 TS 里是另一回事）
FLOW_FIELDS = (
    'flow_instance_id',
    'flow_status',
    'flow_seq',
    'flow_current_node_id',
    'flow_finished_time',
)


def _flow_fields(instance: WfInstance | None) -> dict[str, Any]:
    """一条审批实例 → 台账行 / 详情上的 `flow_*` 字段（实例为 None 时全 None）。"""
    if instance is None:
        return dict.fromkeys(FLOW_FIELDS)
    return {
        'flow_instance_id': instance.id,
        'flow_status': instance.status,
        'flow_seq': instance.seq,
        'flow_current_node_id': instance.current_node_id,
        'flow_finished_time': instance.finished_time,
    }


async def _latest_instances(db: AsyncSession, biz_ids: list[int]) -> dict[int, WfInstance]:
    """一次查出这批台账行各自最新一轮（`seq` 最大）的审批实例 —— 不按行查，避免 N+1。

    `wf_instance` 对业务表是**多态引用**（`biz_type` + `biz_id = wir_record.id`，没有外键），
    一张台账驳回重提就会有多行实例。所以先按 `group by biz_id / max(seq)` 收敛成每台账一行，
    再回连实例本身 —— 而不是「每行一次 `ORDER BY seq DESC LIMIT 1`」（那才是 N+1）。
    """
    if not biz_ids:
        return {}
    latest = (
        select(WfInstance.biz_id, func.max(WfInstance.seq).label('max_seq'))
        .where(WfInstance.biz_type == WIR_BIZ_TYPE, WfInstance.biz_id.in_(biz_ids))
        .group_by(WfInstance.biz_id)
        .subquery()
    )
    rows = (
        await db.scalars(
            select(WfInstance)
            # 回连要同时带 biz_type：`biz_id` 是多态的，光按 id 连会把别的业务的实例连进来
            .join(latest, and_(WfInstance.biz_id == latest.c.biz_id, WfInstance.seq == latest.c.max_seq))
            .where(WfInstance.biz_type == WIR_BIZ_TYPE)
        )
    ).all()
    return {int(row.biz_id): row for row in rows}


async def _with_flow_fields(db: AsyncSession, items: list[dict]) -> list[dict]:
    """给分页结果补最新一轮审批实例的字段（整页一次查询，不按行 N+1）。"""
    flow_map = await _latest_instances(db, [int(item['id']) for item in items if item.get('id') is not None])
    for item in items:
        if item.get('id') is None:
            item.update(_flow_fields(None))
            continue
        item.update(_flow_fields(flow_map.get(int(item['id']))))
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
        # 最新一轮审批实例（没走过审批 → 5 个字段全 None）
        latest = await _latest_instances(db, [int(record.id)])
        for name, value in _flow_fields(latest.get(int(record.id))).items():
            setattr(detail, name, value)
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
        # 每页一次查询补最新一轮审批实例（不是每行一次）
        page_data['items'] = await _with_flow_fields(db, page_data['items'])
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
        record.doc_status = DOC_STATUS_RUNNING
        for i, eff in enumerate(effects):
            run_after_commit(db, f'wir:{pk}:{i}', eff)
        return inst


wir_service = WirService()
