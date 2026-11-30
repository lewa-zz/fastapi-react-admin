"""WIR 审批流的结束回调（挂在表单审批的结束钩子上）。

WIR 是**表单审批**（biz_type='form'）：发起人在审批中心填表单（WIR 名称 / PDF / 位置）
发起，直属主管 → 人事备案 → 抄送交接人走完，`FormHandler.on_finished` 按流程 code
调到这里（`wir_done`）做收尾。

现在 `wir_done` 只是占位（print），以后在这里把审批结果写回台账（建 `wir_record`、
回填 `tml_no` / `pmweb_no` 等）—— `event.form_data` 里有发起人填的字段和主管 / 人事
回填的 `f_doc_no` / `f_tml_no`，以后从这里取。

依赖方向是 wir → workflow（`plugin.toml` 的 `depends_on`）。
"""

from __future__ import annotations

from backend.plugin.workflow.enums import InstanceStatus
from backend.plugin.workflow.handler import FinishEvent, register_finish_hook

#: WIR 流程定义的 code（`wf_definition.code`）
WIR_CODE = 'WIR'


async def wir_done(event: FinishEvent) -> None:  # ruff: ignore[unused-async] —— 结束钩子被 await 调用，占位实现暂无 await
    """WIR 审批通过后的收尾。🔴 现在是占位，只打印；以后在这里写台账 / 回填编号。"""
    if event.status != InstanceStatus.approved:
        return
    print('hello done')


register_finish_hook(WIR_CODE, wir_done)
