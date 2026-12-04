"""工单审批流程的定义（表单 schema + 流程树）。

这里用 Python dict 写清楚「流程长什么样」，和设计器 / 种子 SQL 里存的
`wf_definition_version.form_json` / `model_json` 是同一份 JSON。
数据迁移（落库）和测试（临时建流程）都从这里 import，保证只维护一份。

业务审批的要点：工单数据在业务表（`example_work_order`），**不在审批表单里**；
表单 schema 只声明「审批时填」的字段（审批备注 / 改优先级），发起时 `form_data={}`。
"""

#: 流程定义 code（`wf_definition.code`）
WORKORDER_CODE = 'WORKORDER'

#: 业务类型（`wf_definition.biz_type` / `wf_instance.biz_type`）。不是 'form'，所以是业务审批
WORKORDER_BIZ_TYPE = 'workorder'

#: 表单 schema —— 审批时填的字段（发起时 form_data 为空）
WORKORDER_FORM = {
    'schemaVersion': 1,
    'fields': [
        {'id': 'f_note', 'type': 'textarea', 'label': '审批备注', 'placeholder': '审批时填写'},
        {
            'id': 'f_priority',
            'type': 'select',
            'label': '优先级',
            'options': [
                {'label': '高', 'value': 'high'},
                {'label': '中', 'value': 'medium'},
                {'label': '低', 'value': 'low'},
            ],
        },
    ],
}


def workorder_model() -> dict:
    """流程树：start → 主管审批（直属主管，可填备注 / 改优先级）→ 抄送发起人。

    ⚠️ 业务审批里抄送节点**不能用 `var_user`**（它从 form_data 取人，而业务审批
    form_data 为空），这里用 `initiator`（抄送发起人）演示。
    """
    return {
        'schemaVersion': 1,
        'root': {
            'type': 'start',
            'id': 'start',
            'next': {
                'type': 'approval',
                'id': 'n_approve',
                'name': '主管审批',
                'mode': 'any',
                'assignee': {'kind': 'dept_leader', 'level': 1},
                'onEmpty': 'admin',
                # 主管在这一步能填「审批备注」、改「优先级」
                'fieldPerms': {'f_note': 'editable', 'f_priority': 'editable'},
                'next': {
                    'type': 'cc',
                    'id': 'cc_initiator',
                    'name': '抄送发起人',
                    'targets': [{'kind': 'initiator'}],
                    'next': None,
                },
            },
        },
    }
