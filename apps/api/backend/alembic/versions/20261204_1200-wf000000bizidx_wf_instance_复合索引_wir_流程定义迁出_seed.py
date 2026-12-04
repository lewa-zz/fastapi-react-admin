"""wf_instance (biz_type, biz_id) 复合索引 + WIR 流程定义迁出 workflow 种子 + 附件字段改 readonly

Revision ID: wf000000bizidx
Revises: wir000000docstatus
Create Date: 2026-12-04 12:00:00.000000+08:00

三件事，一条迁移：

1. **复合索引**：`wf_instance.biz_type` 的单列索引换成 `(biz_type, biz_id)`。
   业务单据找在途 / 历史实例永远是这两个条件一起用（`plugin/wir/handler.py` 的
   `_assert_startable`、`runtime_service` 的 `start_for_biz`），单列索引被复合索引
   的前缀覆盖 —— 留着只是多一份写放大，所以一起删掉。

2. **WIR 流程定义搬家**：`code='WIR'`（`biz_type='wir_record'`）原本写在 workflow
   引擎的种子里，现在归 wir 插件（`plugin/wir/sql/*/init_snowflake.sql`）——
   它是业务插件的流程，留在引擎种子里的后果是「卸载 wir、引擎还在」时流程定义
   成一具空壳。种子只对 `fba init` 新建的库生效，升级上来的库靠这条迁移。

3. 🔴 **附件字段 `fieldPerms`：非填写节点从 `hidden` 改 `readonly`**：

   | 字段 | start | n_pmx | n_cb |
   |---|---|---|---|
   | f_doc_pdf（发起人待审 PDF） | editable | readonly | readonly |
   | f_pmx_pdf（PMX 改后 PDF）   | readonly | editable | readonly |
   | f_cb_pdf（CB 签名 PDF）     | readonly | readonly | editable |

   原来 `hidden`：发起人连自己发起时传的那份都看不到，PMX 看不到 CB 的签名件 ——
   而这三份 PDF 就是这条流程的全部内容。`readonly` = 看得见、下载得到、改不了。
   文字字段（`f_pmweb_no` / `f_tml_no` / `f_doc_status`）的权限原样不动。

⚠️ `insert_if_absent` **不覆盖已存在的行**，而这次要改的正是已存在行的 `model_json`，
所以插完还要显式 UPDATE：`wf_definition` 的 draft_form/draft_model，以及该定义名下
**每一个**版本的 form/model（一个定义可能发过好几版，dev 库里就有 v2；旧版本的
fieldPerms 是同一个 bug，「当前发布版本」是哪一条由 `current_version_id` 决定，
全刷才不会漏）。在途实例用的是发起时快照的 `model_snapshot`，不受影响。

⚠️ autogenerate 顺带生成过一条 `wir_record.doc_status` 的**注释**差异（模型注释在
`48017c9` 改过，而 `wir000000docstatus` 只改了可空性）。那是这次之外的历史漂移，
已从本文件里去掉；要对齐注释另开一条迁移 —— 混进来会让「这条迁移只做三件事」不成立。

⚠️ 角色不硬编码 ID：`PMXWIR_001` / `CB` 按 `sys_role.code` 解析（三个方言的 ID 段不同，
生产库的 ID 又只在生产库里成立）。解析不到时 `role_ids=[]` 且 `onEmpty='skip'`，
免得一个「永远找不到审批人」的节点把单子卡死。

实测（2026-12-04，PostgreSQL 16，开发库 `fba`）：`upgrade head` 之后
`pg_indexes` 里 `ix_wf_instance_biz_type_biz_id` 在、`ix_wf_instance_biz_type` 没了；
`wf_definition`(code='WIR') 的版本行 `model_json` 三处 fieldPerms 与上表一致；
`downgrade -1` → `upgrade head` 两趟都过。
"""

import json

import sqlalchemy as sa

from alembic import op
from sqlalchemy.engine import Connection

from backend.plugin.core import check_plugin_installed
from backend.utils.data_migration import (
    DATA_MIGRATION_PK_BASE,
    insert_if_absent,
    scalar,
    seeded_pk_mode,
)
from backend.utils.timezone import timezone

# revision identifiers, used by Alembic.
revision = 'wf000000bizidx'
down_revision = 'wir000000docstatus'
branch_labels = None
depends_on = None

#: 主键用 data migration 专用段（同 `wir000000workflow`：定义 ID 只被自己的版本行引用，
#: 不跨环境引用，不必照抄种子里那个方言相关的 ID）
_DEFINITION_ID = DATA_MIGRATION_PK_BASE + 300_000
_VERSION_ID = DATA_MIGRATION_PK_BASE + 300_001

#: PMX / CB 审核角色（`sys_role.code` 是跨环境稳定键）
_PMX_ROLE_CODE = 'PMXWIR_001'
_CB_ROLE_CODE = 'CB'

_FORM_JSON = (
    '{"schemaVersion": 1, "fields": [{"id": "f_doc_pdf", "type": "attachment", "label": "待审核 PDF", '
    '"required": true}, {"id": "f_pmweb_no", "type": "text", "label": "PMWeb 编号", "required": true, '
    '"placeholder": "PMX 审核时填写"}, '
    '{"id": "f_pmx_pdf", "type": "attachment", "label": "修改后的 PDF", "required": true, '
    '"placeholder": "PMX 审核时上传"}, {"id": "f_tml_no", "type": "text", "label": "TML 编号", "required": true, '
    '"placeholder": "CB 审核时填写"}, {"id": "f_cb_pdf", "type": "attachment", "label": "签名后的 PDF", '
    '"required": true, "placeholder": "CB 审核时上传"}, {"id": "f_doc_status", "type": "select", '
    '"label": "批复状态", "required": true, "options": [{"label": "批准", "value": "approved"}, '
    '{"label": "批准（带意见）", "value": "approved as noted"}]}]}'
)

#: 和 `plugin/wir/sql/*/init_snowflake.sql` 里那份**逐字**一致（角色 ID 与 onEmpty 用占位符，
#: 由 `_model_json()` 填）——「新建的库」和「升级上来的库」才会收敛到同一份数据
_MODEL_TEMPLATE = (
    '{"schemaVersion": 1, "root": {"type": "start", "id": "start", "fieldPerms": {"f_doc_pdf": "editable", '
    '"f_pmweb_no": "hidden", "f_pmx_pdf": "readonly", "f_tml_no": "hidden", "f_cb_pdf": "readonly", '
    '"f_doc_status": "hidden"}, "next": {"type": "approval", "id": "n_pmx", "name": "PMX 审核", "mode": "any", '
    '"assignee": {"kind": "role", "role_ids": ["__PMX_ROLE__"], "scope": "none"}, "onEmpty": "admin", '
    '"actions": null, "fieldPerms": {"f_doc_pdf": "readonly", "f_pmweb_no": "editable", "f_pmx_pdf": "editable", '
    '"f_tml_no": "hidden", "f_cb_pdf": "readonly", "f_doc_status": "hidden"}, "next": {"type": "approval", '
    '"id": "n_cb", "name": "CB 审核", "mode": "any", "assignee": {"kind": "role", "role_ids": ["__CB_ROLE__"], '
    '"scope": "none"}, "onEmpty": "admin", "actions": null, "fieldPerms": {"f_doc_pdf": "readonly", '
    '"f_pmweb_no": "readonly", "f_pmx_pdf": "readonly", "f_tml_no": "editable", "f_cb_pdf": "editable", '
    '"f_doc_status": "editable"}, "next": null}}}}'
)


def _model_json(pmx_role_id: object, cb_role_id: object) -> str:
    """把解析出来的角色 ID 填进模板；解析不到的节点 `role_ids=[]` + `onEmpty='skip'` 兜底"""
    model = json.loads(_MODEL_TEMPLATE)
    pmx_node = model['root']['next']
    for node, role_id in ((pmx_node, pmx_role_id), (pmx_node['next'], cb_role_id)):
        if role_id is None:
            node['assignee']['role_ids'] = []
            node['onEmpty'] = 'skip'  # 角色没配：宁可跳过，也不要在这一步卡死
        else:
            node['assignee']['role_ids'] = [str(role_id)]
            node['onEmpty'] = 'admin'
    text = json.dumps(model, ensure_ascii=False)
    # 占位符必须一个不剩（漏了会写出一个永远解析不到的 role id，而且不报错）
    assert '__PMX_ROLE__' not in text and '__CB_ROLE__' not in text
    return text


def _table(name: str, *columns: str) -> sa.TableClause:
    """只拼列名，不 import ORM 模型（老迁移要跑在「当时那个 schema」上）"""
    return sa.table(name, *[sa.column(c) for c in columns])


def _definition_id(conn: Connection) -> object | None:
    """`code='WIR'` 那条定义的 ID；软删过的排在后面（`deleted` 是「0 或行自己的 id」）"""
    t = _table('wf_definition', 'id', 'code', 'deleted')
    stmt = sa.select(t.c.id).where(t.c.code == 'WIR').order_by(t.c.deleted).limit(1)
    return conn.execute(stmt).scalar()


def upgrade() -> None:
    # ── 1. 索引 ────────────────────────────────────────────────────────────
    op.drop_index(op.f('ix_wf_instance_biz_type'), table_name='wf_instance')
    op.create_index('ix_wf_instance_biz_type_biz_id', 'wf_instance', ['biz_type', 'biz_id'], unique=False)

    # ── 2 & 3. 流程定义搬迁 + fieldPerms ─────────────────────────────────
    if not seeded_pk_mode():
        return  # 自增主键模式没有基础种子，也没有「种子没同步」这个问题
    if not check_plugin_installed('wir'):
        return  # 插件没装，流程定义没有业务归属

    conn = op.get_bind()
    pmx_role_id = scalar(conn, 'sys_role', 'id', code=_PMX_ROLE_CODE)
    cb_role_id = scalar(conn, 'sys_role', 'id', code=_CB_ROLE_CODE)
    # admin 被别人删了也不挡升级（published_by 没有外键，0 = 查不到是谁）
    admin_id = scalar(conn, 'sys_user', 'id', username='admin') or 0
    now = timezone.now()
    model_json = _model_json(pmx_role_id, cb_role_id)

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
            'draft_form_json': _FORM_JSON,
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
            'form_json': _FORM_JSON,
            'model_json': model_json,
            'published_by': admin_id,
            'created_time': now,
            'updated_time': None,
        },
    )

    # 🔴 `insert_if_absent` 对已存在的行什么都不做 —— fieldPerms 的修改必须显式 UPDATE
    definition_id = _definition_id(conn)
    if definition_id is None:
        return

    t_definition = _table('wf_definition', 'id', 'draft_form_json', 'draft_model_json', 'updated_time')
    draft = {'draft_form_json': _FORM_JSON, 'draft_model_json': model_json, 'updated_time': now}
    conn.execute(sa.update(t_definition).where(t_definition.c.id == definition_id).values(**draft))
    # 一个定义可能发过好几版：全刷（旧版本的 fieldPerms 是同一个 bug，且分不清哪个是
    # 「当前发布版本」——那由 current_version_id 决定，按 id 刷比追着它算更不容易漏）
    t_version = _table('wf_definition_version', 'definition_id', 'form_json', 'model_json', 'updated_time')
    published = {'form_json': _FORM_JSON, 'model_json': model_json, 'updated_time': now}
    conn.execute(sa.update(t_version).where(t_version.c.definition_id == definition_id).values(**published))


def downgrade() -> None:
    # 索引回退；**数据和种子不回退** —— 把附件字段退回 hidden 等于「各级上传的 PDF 谁也
    # 看不到」，那不是一个可以「撤销」的功能开关。真要回退，按 git 里的旧种子手工 UPDATE。
    op.drop_index('ix_wf_instance_biz_type_biz_id', table_name='wf_instance')
    op.create_index(op.f('ix_wf_instance_biz_type'), 'wf_instance', ['biz_type'], unique=False)
