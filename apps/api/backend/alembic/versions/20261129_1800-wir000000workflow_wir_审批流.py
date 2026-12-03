"""WIR 业务流程定义（biz_type='wir_record'，业务审批）+ 审批角色

Revision ID: wir000000workflow
Revises: wir000000export
Create Date: 2026-11-29 18:00:00.000000+08:00

给已有的库补一条 WIR 业务流程定义（`code='WIR'`）—— 种子 SQL 只对 `fba init`
新建的库生效，升级上来的库不会跟上（见 `backend/utils/data_migration.py` 开头）。

`autogenerate` 对这条是**空的**（没有模型变更），所以和 `wir000000export` 一样手写。

流程（业务审批，由台账页面发起，不出现在通用发起页）：
    发起（上传待审核 PDF，记 `drt_submitted`）
    → PMX 审核（`PMXWIR_001` 角色，填 PMWeb 编号 + 上传改后 PDF，记 `pmx_submitted`）
    → CB 审核（`CB` 角色，填 TML 编号 + 上传签名 PDF + 选批复状态，记 `cb_inspection`）

审批人规则用 role，角色按 `code` 解析（外键按业务键，不硬编码 ID）。`onEmpty='admin'`
—— 角色没配人时转超级管理员，PMX / CB 都是必填编号的核心环节，不跳过。

结束回写台账见 `plugin/wir/handler.py` 的 `WirHandler.on_finished`。
"""

import json

from alembic import op
from sqlalchemy.engine import Connection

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
_PMX_ROLE_ID = DATA_MIGRATION_PK_BASE + 300_010
_CB_ROLE_ID = DATA_MIGRATION_PK_BASE + 300_011

#: PMX 审核角色（Rico 在界面上建的「wir 审核pmx」，code 是稳定键）
_PMX_ROLE_CODE = 'PMXWIR_001'
#: CB 审核角色（本迁移创建）
_CB_ROLE_CODE = 'CB'

_FORM = {
    'schemaVersion': 1,
    'fields': [
        {'id': 'f_doc_pdf', 'type': 'attachment', 'label': '待审核 PDF', 'required': True},
        {'id': 'f_pmweb_no', 'type': 'text', 'label': 'PMWeb 编号', 'required': True, 'placeholder': 'PMX 审核时填写'},
        {
            'id': 'f_pmx_pdf',
            'type': 'attachment',
            'label': '修改后的 PDF',
            'required': True,
            'placeholder': 'PMX 审核时上传',
        },
        {'id': 'f_tml_no', 'type': 'text', 'label': 'TML 编号', 'required': True, 'placeholder': 'CB 审核时填写'},
        {
            'id': 'f_cb_pdf',
            'type': 'attachment',
            'label': '签名后的 PDF',
            'required': True,
            'placeholder': 'CB 审核时上传',
        },
        {
            'id': 'f_doc_status',
            'type': 'select',
            'label': '批复状态',
            'required': True,
            'options': [
                {'label': '批准', 'value': 'approved'},
                {'label': '批准（带意见）', 'value': 'approved as noted'},
            ],
        },
    ],
}


def _model(pmx_role_id: str | None, cb_role_id: str | None) -> dict:
    return {
        'schemaVersion': 1,
        'root': {
            'type': 'start',
            'id': 'start',
            # 发起人只填「待审核 PDF」，编号 / 批复状态是审批人填的
            'fieldPerms': {
                'f_pmweb_no': 'hidden',
                'f_pmx_pdf': 'hidden',
                'f_tml_no': 'hidden',
                'f_cb_pdf': 'hidden',
                'f_doc_status': 'hidden',
            },
            'next': {
                'type': 'approval',
                'id': 'n_pmx',
                'name': 'PMX 审核',
                'mode': 'any',
                'assignee': {'kind': 'role', 'role_ids': [pmx_role_id] if pmx_role_id else [], 'scope': 'none'},
                'onEmpty': 'admin',
                'actions': None,
                'fieldPerms': {
                    'f_pmweb_no': 'editable',
                    'f_pmx_pdf': 'editable',
                    'f_tml_no': 'hidden',
                    'f_cb_pdf': 'hidden',
                    'f_doc_status': 'hidden',
                },
                'next': {
                    'type': 'approval',
                    'id': 'n_cb',
                    'name': 'CB 审核',
                    'mode': 'any',
                    'assignee': {'kind': 'role', 'role_ids': [cb_role_id] if cb_role_id else [], 'scope': 'none'},
                    'onEmpty': 'admin',
                    'actions': None,
                    'fieldPerms': {
                        'f_pmweb_no': 'readonly',
                        'f_pmx_pdf': 'readonly',
                        'f_tml_no': 'editable',
                        'f_cb_pdf': 'editable',
                        'f_doc_status': 'editable',
                    },
                    'next': None,
                },
            },
        },
    }


def _upsert_role(conn: Connection, role_id: int, code: str, name: str, remark: str) -> None:
    insert_if_absent(
        conn,
        'sys_role',
        {'code': code},
        {
            'id': role_id,
            'name': name,
            'status': 1,
            'is_filter_scopes': True,
            'remark': remark,
            'created_time': timezone.now(),
            'updated_time': None,
        },
    )


def upgrade() -> None:
    if not seeded_pk_mode():
        return  # 自增主键模式没有基础种子，也没有「种子没同步」这个问题
    if not check_plugin_installed('wir'):
        return  # 插件没装，流程定义没有业务归属

    conn = op.get_bind()
    # 审批角色：CB 本迁移创建；PMXWIR_001 按 code 认（Rico 在界面上建过，已有库不重复插）
    _upsert_role(conn, _PMX_ROLE_ID, _PMX_ROLE_CODE, 'WIR 审核', 'WIR 业务流程的 PMX 审核角色')
    _upsert_role(conn, _CB_ROLE_ID, _CB_ROLE_CODE, 'CB 审核', 'WIR 业务流程的 CB 审核角色')
    pmx_role_id = str(scalar(conn, 'sys_role', 'id', code=_PMX_ROLE_CODE) or '')
    cb_role_id = str(scalar(conn, 'sys_role', 'id', code=_CB_ROLE_CODE) or '')
    admin_id = scalar(conn, 'sys_user', 'id', username='admin')
    now = timezone.now()

    form_json = json.dumps(_FORM, ensure_ascii=False)
    model_json = json.dumps(_model(pmx_role_id, cb_role_id), ensure_ascii=False)

    insert_if_absent(
        conn,
        'wf_definition',
        {'code': 'WIR'},
        {
            'id': _DEFINITION_ID,
            'name': 'WIR 业务流程',
            'biz_type': 'wir_record',
            'category': '项目管理',
            'icon': 'mdi:clipboard-check-outline',
            'description': 'WIR 台账审批：发起（待审核 PDF）→ PMX 审核（PMWeb 编号）→ CB 审核（TML 编号 + 批复状态）',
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
    # ⚠️ 只删本迁移创建的 CB 角色。PMXWIR_001 是用户在界面上手动建的角色，
    # 删它会把用户配的菜单授权 / 用户绑定一起带走（实测踩过），不能删。
    delete_by_key(conn, 'sys_role', code=_CB_ROLE_CODE)
