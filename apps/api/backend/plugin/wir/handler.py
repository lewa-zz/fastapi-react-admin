"""WIR 业务审批处理器（biz_type='wir_record'）。

WIR 台账的审批是**业务审批**：台账行是业务对象（`wir_record`），审批实例只存
`biz_type` + `biz_id` 指回它。发起由台账页面走 `start_for_biz`，不出现在通用发起页。

流程（code='WIR'，「WIR 业务流程」）：
    发起（上传待审 PDF，记 `drt_submitted`）
    → PMX 审核（`PMXWIR_001` 角色，填 PMWeb 编号 + 上传改后 PDF，记 `pmx_submitted`）
    → CB 审核（`CB` 角色，填 TML 编号 + 上传签名 PDF + 选批复状态，记 `cb_inspection`）

结束回调 `on_finished`（审批事务内，只改业务表）：
- approved：把 PMX / CB 填的编号和 CB 选的批复状态写回台账，日期取审批动作时间
- rejected：`doc_status` 保持 Pending Review、意见进 `comment`，可以重新发起
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from backend.common.exception import errors
from backend.common.i18n import t
from backend.plugin.wir.crud.crud_wir import wir_record_dao
from backend.plugin.wir.model.wir import (
    DOC_STATUS_APPROVED,
    DOC_STATUS_PENDING,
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
    from sqlalchemy.ext.asyncio import AsyncSession

#: 业务审批的 biz_type（`wf_definition.biz_type` / `wf_instance.biz_type`）
WIR_BIZ_TYPE = 'wir_record'
#: WIR 业务流程定义的 code（`wf_definition.code`）
WIR_CODE = 'WIR'

#: 流程树里的节点 ID（发起 / 回写时按节点取审批时间）
_NODE_PMX = 'n_pmx'
_NODE_CB = 'n_cb'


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
        """标题 / 摘要 / 条件变量。WIR 没有条件分支，只给标题（检查内容）和摘要（别称）。"""
        record = await wir_record_dao.get(db, biz_id) if biz_id is not None else None
        if record is None:
            return BizSnapshot(title='WIR 台账')
        return BizSnapshot(
            title=record.description or record.another_desc or 'WIR 台账',
            summary=record.another_desc or record.description,
        )

    async def assert_start_allowed(self, db: AsyncSession, biz_id: int | None, user_id: int) -> None:
        """发起前置：记录存在、还没批复（Pending Review）、没有在途流程。"""
        record = await wir_record_dao.get(db, biz_id) if biz_id is not None else None
        if record is None:
            raise errors.NotFoundError(msg=t('error.wir.record_not_found', pk=biz_id))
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

    async def on_finished(self, db: AsyncSession, biz_id: int | None, event: FinishEvent) -> None:
        """流程终态兜底：驳回意见进「顾问意见」；approved 的字段已由节点回调逐步写回。"""
        if event.status != InstanceStatus.approved:
            if event.status == InstanceStatus.rejected and biz_id is not None:
                record = await wir_record_dao.get(db, biz_id)
                if record is not None and event.opinion:
                    # 驳回意见进「顾问意见」，批复状态保持 Pending Review，可重新发起
                    record.comment = event.opinion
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
        if record.doc_status == DOC_STATUS_PENDING:
            record.doc_status = form_data.get('f_doc_status') or DOC_STATUS_APPROVED


register_handler(WirHandler())
