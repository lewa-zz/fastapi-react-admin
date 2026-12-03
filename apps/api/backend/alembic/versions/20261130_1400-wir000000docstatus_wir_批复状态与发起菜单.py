"""WIR 批复状态三态（doc_status 非空）+ 「发起流程」菜单

Revision ID: wir000000docstatus
Revises: example000000menu
Create Date: 2026-11-30 14:00:00.000000+08:00

1. `wir_record.doc_status` 从可空、两种旧值（Approved / Approved as Noted）改成
   三态非空：approved / approved as noted / Pending Review（默认）。存量回填：
   NULL → Pending Review、'Approved' → approved、'Approved as Noted' → approved as noted。
2. WIR 台账加「发起流程」按钮菜单（`wir:record:start`），授权 STAFF 和 PMXWIR_001
   （有台账权限的角色都能发起业务审批）。

SQL Server 下 `doc_status` 有索引（模型 `index=True`），改可空性 NULL → NOT NULL 被索引挡住
（`ae000000notifybot` 实测），所以先删索引、改列、再建。
"""

import sqlalchemy as sa

from alembic import op

from backend.plugin.core import check_plugin_installed
from backend.utils.data_migration import (
    DATA_MIGRATION_PK_BASE,
    add_menu,
    delete_by_key,
    grant_menu,
    scalar,
    seeded_pk_mode,
)

# revision identifiers, used by Alembic.
revision = 'wir000000docstatus'
down_revision = 'example000000menu'
branch_labels = None
depends_on = None

#: 三个方言的 sys_menu 共用同一套 ID（照抄种子，让升级库和新建库收敛）
_START_FLOW_MENU_ID = 2049629108299000112
_DOC_STATUS_INDEX = 'ix_wir_record_doc_status'
_START_PERM_ROLES = ('STAFF', 'PMXWIR_001')
#: WIR 台账的既有菜单（查询 / 增删改 / 类型 / 导入 / 导出）—— 权限码见 wir 插件种子
_WIR_MENUS = (
    'QueryWir',
    'AddWir',
    'EditWir',
    'DeleteWir',
    'AddWirType',
    'EditWirType',
    'DeleteWirType',
    'ImportWir',
    'ExportWirRecord',
)


def _doc_status_type(dialect_name: str) -> sa.String:
    return sa.Unicode(length=64) if dialect_name == 'mssql' else sa.String(length=64)


def _alter_doc_status(dialect_name: str, *, nullable: bool) -> None:
    if nullable and dialect_name == 'mssql':
        # NOT NULL → NULL 方向不挡索引（ae000000notifybot 实测），直接改
        op.alter_column('wir_record', 'doc_status', existing_type=_doc_status_type(dialect_name), nullable=True)
        return
    if dialect_name == 'mssql':
        op.drop_index(_DOC_STATUS_INDEX, table_name='wir_record')
    op.alter_column('wir_record', 'doc_status', existing_type=_doc_status_type(dialect_name), nullable=nullable)
    if dialect_name == 'mssql':
        op.create_index(op.f(_DOC_STATUS_INDEX), 'wir_record', ['doc_status'])


def upgrade() -> None:
    if not check_plugin_installed('wir'):
        return  # 插件没装就没有 wir_record 表，也没有菜单要补
    conn = op.get_bind()
    dialect_name = conn.dialect.name

    # ── 1. doc_status：回填三态 + 非空（UPDATE 幂等，精确匹配执行后无剩余）──
    op.execute("UPDATE wir_record SET doc_status = 'Pending Review' WHERE doc_status IS NULL OR doc_status = ''")
    op.execute("UPDATE wir_record SET doc_status = 'approved' WHERE doc_status = 'Approved'")
    op.execute("UPDATE wir_record SET doc_status = 'approved as noted' WHERE doc_status = 'Approved as Noted'")
    _alter_doc_status(dialect_name, nullable=False)

    # ── 2. 「发起流程」菜单 + 授权（种子同步语义，只对雪花模式有意义）──
    if not seeded_pk_mode():
        return
    add_menu(
        conn,
        menu_id=_START_FLOW_MENU_ID,
        name='StartWirFlow',
        title='发起流程',
        parent_name='PluginWir',
        perms='wir:record:start',
        menu_type=2,
        sort=9,
    )
    for offset, code in enumerate(_START_PERM_ROLES, start=1):
        grant_menu(
            conn,
            row_id=DATA_MIGRATION_PK_BASE + 500_000 + offset,
            role_code=code,
            menu_name='StartWirFlow',
        )
    # 台账的既有菜单授权（查询 / 增删改 / 类型 / 导入 / 导出）也按角色补一份 ——
    # 种子里有这批授权，升级上来的库如果没有（用户手动建的角色、或被重建过）在这里补齐
    for offset, code in enumerate(_START_PERM_ROLES, start=1):
        for j, menu_name in enumerate(_WIR_MENUS, start=1):
            grant_menu(
                conn,
                row_id=DATA_MIGRATION_PK_BASE + 500_100 + offset * 100 + j,
                role_code=code,
                menu_name=menu_name,
            )
    # PMX / CB 审核人要在审批表单里上传改后 / 签名的 PDF，需要文件上传权限
    grant_menu(conn, row_id=DATA_MIGRATION_PK_BASE + 500_400, role_code='PMXWIR_001', menu_name='UploadSysFile')
    grant_menu(conn, row_id=DATA_MIGRATION_PK_BASE + 500_401, role_code='CB', menu_name='UploadSysFile')


def downgrade() -> None:
    if not check_plugin_installed('wir'):
        return
    conn = op.get_bind()
    dialect_name = conn.dialect.name

    # 先删授权行再删菜单 —— 反过来的话 `delete_by_key` 拿不到菜单 ID，授权行会留成悬空
    if seeded_pk_mode():
        for code in _START_PERM_ROLES:
            role_id = scalar(conn, 'sys_role', 'id', code=code)
            menu_id = scalar(conn, 'sys_menu', 'id', name='StartWirFlow')
            if role_id is not None and menu_id is not None:
                delete_by_key(conn, 'sys_role_menu', role_id=role_id, menu_id=menu_id)
        delete_by_key(conn, 'sys_menu', name='StartWirFlow')

    _alter_doc_status(dialect_name, nullable=True)
