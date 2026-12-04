"""工单审批流定义（biz_type='workorder'，业务审批）

Revision ID: example000000workorder
Revises: wir000000workflow
Create Date: 2026-11-30 10:30:00.000000+08:00

给已有的库补一条工单审批流定义（`code='WORKORDER'`）—— 种子 SQL 只对 `fba init`
新建的库生效，升级上来的库不会跟上。流程的 form / model 从 `plugin/example_workorder/flow.py`
import，保证和数据迁移里落库的是同一份（不复制一份 JSON 让两边走偏）。

`autogenerate` 对这条是**空的**（没有模型变更），所以手写。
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
revision = 'example000000workorder'
down_revision = 'wir000000workflow'
branch_labels = None
depends_on = None

#: 主键用 data migration 专用段（wf_definition 的 ID 只被 version 引用，不跨环境引用）
_DEFINITION_ID = DATA_MIGRATION_PK_BASE + 400_000
_VERSION_ID = DATA_MIGRATION_PK_BASE + 400_001


def upgrade() -> None:
    if not seeded_pk_mode():
        return
    if not check_plugin_installed('example_workorder'):
        return  # 插件没装，流程定义没有业务归属

    # 延迟 import：迁移可能在插件目录还没就位时被别的环境加载
    from backend.plugin.example_workorder.flow import WORKORDER_CODE, WORKORDER_FORM, workorder_model

    conn = op.get_bind()
    admin_id = scalar(conn, 'sys_user', 'id', username='admin')
    now = timezone.now()

    form_json = json.dumps(WORKORDER_FORM, ensure_ascii=False)
    model_json = json.dumps(workorder_model(), ensure_ascii=False)

    insert_if_absent(
        conn,
        'wf_definition',
        {'code': WORKORDER_CODE},
        {
            'id': _DEFINITION_ID,
            'name': '工单审批',
            'biz_type': 'workorder',
            'category': '示例',
            'icon': 'mdi:clipboard-check-outline',
            'description': '工单任务示例：直属主管审批 → 抄送发起人',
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
    delete_by_key(conn, 'wf_definition', code='WORKORDER')
