"""WIR 审批流定义（biz_type='form'，表单审批）

Revision ID: wir000000workflow
Revises: wir000000export
Create Date: 2026-11-29 18:00:00.000000+08:00

给已有的库补一条 WIR 审批流定义（`code='WIR'`）—— 种子 SQL 只对 `fba init`
新建的库生效，升级上来的库不会跟上（见 `backend/utils/data_migration.py` 开头）。

`autogenerate` 对这条是**空的**（没有模型变更），所以和 `wir000000export` 一样手写。

流程：直属主管（dept_leader，填 WIR DOC 编号）→ 人事备案（role，填 TML 备号）→
抄送交接人（表单选的「交接人」）。结束回调见 `plugin/wir/handler.py` 的
`wir_done`（挂在 `FormHandler` 的结束钩子上，`approved` 时调）。

⚠️ 「人事备案」用 role 规则，角色按 `FINANCE_STAFF` 的 code 解析（和请假示例流程
同一套演示角色）—— 系统种子没有独立的「人事」角色。查不到角色时 `role_ids` 为空，
`onEmpty='skip'` 会让这一步跳过（不卡单），管理员之后在设计器里改指向真实的人事角色。
"""

import json

from alembic import op

from backend.plugin.core import check_plugin_installed
from backend.utils.data_migration import (
    DATA_MIGRATION_PK_BASE,
    delete_by_key,
    insert_if_absent,
    scalar,
    seeded_pk_mode,
)
from backend.utils.timezone import timezone

# revision identifiers, used by Alembic.
revision = 'wir000000workflow'
down_revision = 'wir000000export'
branch_labels = None
depends_on = None

#: 主键用 data migration 专用段（wf_definition 的 ID 只被 version 引用，不跨环境引用，
#: 不必照抄种子里那个方言相关的 ID）
_DEFINITION_ID = DATA_MIGRATION_PK_BASE + 300_000
_VERSION_ID = DATA_MIGRATION_PK_BASE + 300_001

#: 「人事备案」节点的角色，按 code 解析（演示种子只有这个角色沾边，没有独立「人事」）
_HR_ROLE_CODE = 'FINANCE_STAFF'

_FORM = {
    'schemaVersion': 1,
    'fields': [
        {'id': 'f_name', 'type': 'text', 'label': 'WIR 名称', 'required': True},
        {'id': 'f_file', 'type': 'attachment', 'label': 'PDF 文件', 'required': True},
        {'id': 'f_location', 'type': 'text', 'label': 'WIR 位置', 'required': True},
        {'id': 'f_handover', 'type': 'user', 'label': '交接人'},
        {'id': 'f_doc_no', 'type': 'text', 'label': 'WIR DOC 编号', 'required': True, 'placeholder': '主管审批时填写'},
        {'id': 'f_tml_no', 'type': 'text', 'label': 'TML 备号', 'required': True, 'placeholder': '人事备案时填写'},
    ],
}


def _model(hr_role_id: str | None) -> dict:
    return {
        'schemaVersion': 1,
        'root': {
            'type': 'start',
            'id': 'start',
            'fieldPerms': {'f_doc_no': 'hidden', 'f_tml_no': 'hidden'},
            'next': {
                'type': 'approval',
                'id': 'n_leader',
                'name': '直属主管',
                'mode': 'any',
                'assignee': {'kind': 'dept_leader', 'level': 1},
                'onEmpty': 'admin',
                'actions': None,
                'fieldPerms': {'f_doc_no': 'editable', 'f_tml_no': 'hidden'},
                'next': {
                    'type': 'approval',
                    'id': 'n_hr',
                    'name': '人事备案',
                    'mode': 'any',
                    'assignee': {'kind': 'role', 'role_ids': [hr_role_id] if hr_role_id else [], 'scope': 'none'},
                    'onEmpty': 'skip',
                    'actions': [],
                    'fieldPerms': {'f_doc_no': 'readonly', 'f_tml_no': 'editable'},
                    'next': {
                        'type': 'cc',
                        'id': 'cc_handover',
                        'name': '抄送交接人',
                        'targets': [{'kind': 'var_user', 'field': 'f_handover'}],
                        'next': None,
                    },
                },
            },
        },
    }


def upgrade() -> None:
    if not seeded_pk_mode():
        return  # 自增主键模式没有基础种子，也没有「种子没同步」这个问题
    if not check_plugin_installed('wir'):
        return  # 插件没装，流程定义没有业务归属

    conn = op.get_bind()
    hr_role_id = scalar(conn, 'sys_role', 'id', code=_HR_ROLE_CODE)
    admin_id = scalar(conn, 'sys_user', 'id', username='admin')
    now = timezone.now()

    form_json = json.dumps(_FORM, ensure_ascii=False)
    model_json = json.dumps(_model(hr_role_id), ensure_ascii=False)

    insert_if_absent(
        conn,
        'wf_definition',
        {'code': 'WIR'},
        {
            'id': _DEFINITION_ID,
            'name': 'WIR 审批',
            'biz_type': 'form',
            'category': '项目管理',
            'icon': 'mdi:clipboard-check-outline',
            'description': 'WIR 提交审批：直属主管 → 人事备案 → 抄送交接人',
            'status': 'published',
            'draft_form_json': form_json,
            'draft_model_json': model_json,
            'current_version_id': _VERSION_ID,
            'sort': 0,
            'created_time': now,
            'updated_time': None,
            'deleted': 0,
            'deleted_time': None,
        },
    )
    insert_if_absent(
        conn,
        'wf_definition_version',
        {'definition_id': _DEFINITION_ID, 'version_no': 1},
        {
            'id': _VERSION_ID,
            'form_json': form_json,
            'model_json': model_json,
            'published_by': admin_id,
            'created_time': now,
            'updated_time': None,
        },
    )


def downgrade() -> None:
    if not seeded_pk_mode():
        return
    conn = op.get_bind()
    delete_by_key(conn, 'wf_definition_version', definition_id=_DEFINITION_ID, version_no=1)
    delete_by_key(conn, 'wf_definition', code='WIR')
