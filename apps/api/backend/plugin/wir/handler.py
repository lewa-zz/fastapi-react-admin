"""WIR 业务审批处理器（biz_type='wir_record'）。

WIR 台账的审批是**业务审批**：台账行是业务对象（`wir_record`），审批实例只存
`biz_type` + `biz_id` 指回它。发起由台账页面走 `start_for_biz`，不出现在通用发起页。

流程（code='WIR'，「WIR 业务流程」）：
    发起（上传待审 PDF，记 `drt_submitted`）
    → PMX 审核（`PMXWIR_001` 角色，填 PMWeb 编号 + 上传改后 PDF，记 `pmx_submitted`）
    → CB 审核（`CB` 角色，填 TML 编号 + 上传签名 PDF + 选批复状态，记 `cb_inspection`）

结束回调 `on_finished`（审批事务内，只改业务表）：
- approved：把 PMX / CB 填的编号和 CB 选的批复状态写回台账，日期取审批动作时间；
  另外把 CB 签名 PDF 的**落盘路径**写进 `filepath`
- rejected：`doc_status` 保持 Pending Review、意见进 `comment`，可以重新发起

摘要 `snapshot().summary` 拼的是台账的业务信息（TML / PMWeb / 专业 / DC / 提交方 /
类型），有值才拼。它在**发起时**存进 `wf_instance.summary`，所以每一步办完还要按
台账的当前值刷一次 —— 否则审核人看到的永远是发起那一刻的摘要，而 PMWeb / TML
编号恰恰是发起之后才由 PMX / CB 填的（那才是审核人最需要看的两个号）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update

from backend.app.admin.model import File
from backend.common.exception import errors
from backend.common.i18n import t
from backend.plugin.wir.crud.crud_wir import wir_record_dao
from backend.plugin.wir.model.wir import (
    DOC_STATUS_APPROVED,
    DOC_STATUS_PENDING,
    DOC_STATUS_RUNNING,
    WirRecord,
)
from backend.plugin.workflow.enums import Action, InstanceStatus
from backend.plugin.workflow.handler import (
    BizSnapshot,
    FinishEvent,
    NodeFinishedEvent,
    register_handler,
)
from backend.plugin.workflow.model.workflow import WfInstance
from backend.utils.timezone import timezone

if TYPE_CHECKING:
    from collections.abc import Iterable

    from sqlalchemy.ext.asyncio import AsyncSession

#: 业务审批的 biz_type（`wf_definition.biz_type` / `wf_instance.biz_type`）
WIR_BIZ_TYPE = 'wir_record'
#: WIR 业务流程定义的 code（`wf_definition.code`）
WIR_CODE = 'WIR'

#: 流程树里的节点 ID（发起 / 回写时按节点取审批时间）
_NODE_PMX = 'n_pmx'
_NODE_CB = 'n_cb'

#: `f_cb_pdf` 是 attachment 字段 —— 存的是 `sys_file.id` 的字符串数组，不是路径
_FIELD_CB_PDF = 'f_cb_pdf'
#: 多个签名件拼进 `filepath` 的分隔符（同一份单子挂两份 PDF 时）
_FILEPATH_SEP = '、'
#: `wf_instance.summary` 的列宽（`UniversalStr(512)`），超了要截断
_SUMMARY_MAX = 512

#: 摘要里拼的业务字段（顺序即显示顺序，空值跳过）
_SUMMARY_FIELDS: tuple[tuple[str, str], ...] = (
    ('TML', 'tml_no'),
    ('PMWeb', 'pmweb_no'),
    ('专业', 'discipline'),
    ('DC', 'dc'),
    ('提交方', 'from_party'),
    ('类型', 'doc_type'),
)


def _summary_of(record: WirRecord) -> str | None:
    """台账的业务摘要：`TML: xxx · 专业: BMS · DC: DC1-Fitout · 提交方: DRT`。

    有值才拼；一个业务字段都没有时回落到别称 / 检查内容（改之前的行为）。
    """
    parts: list[str] = []
    for label, attr in _SUMMARY_FIELDS:
        value = (getattr(record, attr) or '').strip()
        if value:
            parts.append(f'{label}: {value}')
    text = ' · '.join(parts)
    if not text:
        fallback = record.another_desc or record.description or ''
        return fallback[:_SUMMARY_MAX] or None
    tail = (record.another_desc or '').strip()
    if tail:
        text = f'{text} · {tail}'
    # 摘要列是 UniversalStr(512)，超了数据库那边会截断 / 报错，这里先收口
    return text[:_SUMMARY_MAX]


async def _file_paths(db: AsyncSession, file_ids: Iterable[Any]) -> list[str]:
    """`sys_file.id` 数组 → 落盘路径数组（`File.path`，相对落盘根目录，不是原名）。

    `attachment` 字段的值是文件 ID，不是路径 —— 必须过一道 `sys_file` 才拿得到
    能落进 `wir_record.filepath` 的那一串。查不到 / 已回收的文件跳过，顺序按入参。
    """
    ids: list[int] = []
    for raw in file_ids or ():
        try:
            fid = int(str(raw).strip())
        except (TypeError, ValueError):
            continue
        if fid > 0 and fid not in ids:
            ids.append(fid)
    if not ids:
        return []
    rows = (await db.execute(select(File.id, File.path).where(File.id.in_(ids), File.deleted == 0))).all()
    found = {int(row[0]): (row[1] or '') for row in rows}
    return [found[fid] for fid in ids if found.get(fid)]


async def _refresh_instance_summary(db: AsyncSession, record: WirRecord) -> None:
    """把在途实例的摘要刷成台账当前值（发起时存的那份里还没有 PMWeb / TML 号）。

    只动 `summary` 一列、只动 `running` 的实例 —— 状态 / 版本号的乐观锁归
    `runtime_service` 管，这里不碰。没有在途实例（已结束）就什么都不做。
    """
    await db.execute(
        update(WfInstance)
        .where(
            WfInstance.biz_type == WIR_BIZ_TYPE,
            WfInstance.biz_id == record.id,
            WfInstance.status == InstanceStatus.running.value,
        )
        .values(summary=_summary_of(record))
    )


class WirHandler:
    """WIR 台账的业务审批处理器"""

    biz_type: str = WIR_BIZ_TYPE
    #: 节点没配 actions 时可用的动作（必备的同意 / 驳回不在里面）
    default_actions: frozenset[Action] = frozenset({
        Action.transfer,
        Action.cc,
        Action.send_back,
        Action.add_sign,
    })

    async def snapshot(self, db: AsyncSession, biz_id: int | None, form_data: dict[str, Any]) -> BizSnapshot:
        """标题 / 摘要 / 条件变量。WIR 没有条件分支，只给标题（检查内容）和摘要（业务信息）。"""
        record = await wir_record_dao.get(db, biz_id) if biz_id is not None else None
        if record is None:
            return BizSnapshot(title='WIR 台账')
        return BizSnapshot(
            title=record.description or record.another_desc or 'WIR 台账',
            summary=_summary_of(record),
        )

    async def assert_start_allowed(self, db: AsyncSession, biz_id: int | None, user_id: int) -> None:
        """发起前置：记录存在、还没批复（Pending Review）、没有在途流程。"""
        record = await wir_record_dao.get(db, biz_id) if biz_id is not None else None
        if record is None:
            raise errors.NotFoundError(msg=t('error.wir.record_not_found', pk=biz_id))
        if record.doc_status == DOC_STATUS_RUNNING:
            raise errors.ConflictError(msg=t('error.wir.flow_in_progress'))
        if record.doc_status != DOC_STATUS_PENDING:
            raise errors.ConflictError(msg=t('error.wir.already_settled', status=record.doc_status))
        running = await db.scalar(
            select(WfInstance.id)
            .where(
                WfInstance.biz_type == WIR_BIZ_TYPE,
                WfInstance.biz_id == biz_id,
                WfInstance.status == InstanceStatus.running.value,
            )
            .limit(1)
        )
        if running is not None:
            raise errors.ConflictError(msg=t('error.wir.flow_in_progress'))

    async def assert_view_allowed(self, db: AsyncSession, biz_id: int | None, user_id: int) -> None:
        """台账是项目级共享记录（数据权限豁免），不额外限制审批详情可见性。"""
        return

    async def on_node_finished(self, db: AsyncSession, biz_id: int | None, event: NodeFinishedEvent) -> None:
        """每一步办完就回写（不是等整张单走完）。

        - PMX 审核完成：PMWeb 编号 + PMX 提交日期
        - CB 审核完成：TML 编号 + CB 审核日期 + 批复状态（CB 选的）

        写回之后顺手把在途实例的摘要刷成台账当前值 —— 发起那一刻还没有 PMWeb /
        TML 号，不刷的话审核人看到的摘要永远缺这两个号。
        """
        record = await wir_record_dao.get(db, biz_id) if biz_id is not None else None
        if record is None:
            return
        form_data = event.form_data or {}
        if event.node_id == _NODE_PMX:
            if form_data.get('f_pmweb_no'):
                record.pmweb_no = form_data['f_pmweb_no']
            record.pmx_submitted = timezone.now()
        elif event.node_id == _NODE_CB:
            if form_data.get('f_tml_no'):
                record.tml_no = form_data['f_tml_no']
            record.cb_inspection = timezone.now()
            record.doc_status = form_data.get('f_doc_status') or DOC_STATUS_APPROVED
        await _refresh_instance_summary(db, record)

    async def on_finished(self, db: AsyncSession, biz_id: int | None, event: FinishEvent) -> None:
        """流程终态兜底：驳回意见进「顾问意见」；approved 的字段已由节点回调逐步写回。"""
        if event.status != InstanceStatus.approved:
            if event.status == InstanceStatus.rejected and biz_id is not None:
                record = await wir_record_dao.get(db, biz_id)
                if record is not None:
                    if event.opinion:
                        # 驳回意见进「顾问意见」
                        record.comment = event.opinion
                    # 驳回：批复状态从 Running 改回 Pending Review，可重新发起
                    record.doc_status = DOC_STATUS_PENDING
            return
        # approved 兜底：节点回调正常情况下已写，这里只补没写上的（拿回 / 重走等边缘情形）
        record = await wir_record_dao.get(db, biz_id) if biz_id is not None else None
        if record is None:
            return
        form_data = event.form_data or {}
        if not record.pmweb_no and form_data.get('f_pmweb_no'):
            record.pmweb_no = form_data['f_pmweb_no']
        if not record.tml_no and form_data.get('f_tml_no'):
            record.tml_no = form_data['f_tml_no']
        if record.doc_status in (DOC_STATUS_PENDING, DOC_STATUS_RUNNING):
            record.doc_status = form_data.get('f_doc_status') or DOC_STATUS_APPROVED
        # 签字件：`f_cb_pdf` 是 sys_file 的 ID 数组，落进台账的是文件路径（`File.path`）
        paths = await _file_paths(db, form_data.get(_FIELD_CB_PDF) or [])
        if paths:
            record.filepath = _FILEPATH_SEP.join(paths)


register_handler(WirHandler())
