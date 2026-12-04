"""工单任务的菜单 + 权限码

Revision ID: example000000menu
Revises: 649e70c2e47d
Create Date: 2026-11-30 11:30:00.000000+08:00

给已有的库补「工单任务」菜单（挂 `workorder:list` / `workorder:add` 权限码）。
父级是「项目管理」（`sys_menu.name = 'Project'`，WIR 建的），按 name 解析、不硬编码 ID。

⚠️ 教学示例简化：菜单**只走数据迁移**，种子 SQL 里是 `SELECT 1;` 占位 ——
所以 `fba init` 新建的库没有这条菜单，要 `pnpm db:upgrade` 补。生产插件应在
3 方言 `init_snowflake.sql` 里也灌一份（ID 三段和这里照抄同一套），两边收敛。
"""

from alembic import op

from backend.plugin.core import check_plugin_installed
from backend.utils.data_migration import (
    DATA_MIGRATION_PK_BASE,
    add_menu,
    delete_by_key,
    grant_menu,
    seeded_pk_mode,
)

# revision identifiers, used by Alembic.
revision = 'example000000menu'
down_revision = '649e70c2e47d'
branch_labels = None
depends_on = None

#: 菜单 ID 用「项目管理」下独立的 0301 段（WIR 用 0101、材料用 0201，不冲突）。
#: 三个方言的 sys_menu 共用同一套 ID，照抄一份让升级库和新建库收敛。
_PAGE_ID = 2049629108299000301
_QUERY_ID = 2049629108299000302
_ADD_ID = 2049629108299000303


def upgrade() -> None:
    if not seeded_pk_mode():
        return
    if not check_plugin_installed('example_workorder'):
        return

    conn = op.get_bind()
    add_menu(
        conn,
        menu_id=_PAGE_ID,
        name='PluginWorkOrder',
        title='工单任务',
        parent_name='Project',
        path='/project/work-order',
        icon='fe:clipboard-check',
        menu_type=1,
        sort=3,
        display=1,
    )
    add_menu(
        conn,
        menu_id=_QUERY_ID,
        name='QueryWorkOrder',
        title='查询',
        parent_name='PluginWorkOrder',
        perms='workorder:list',
        menu_type=2,
        sort=0,
    )
    add_menu(
        conn,
        menu_id=_ADD_ID,
        name='AddWorkOrder',
        title='发起工单',
        parent_name='PluginWorkOrder',
        perms='workorder:add',
        menu_type=2,
        sort=1,
    )
    # 授权给普通员工（STAFF）：工单发起是员工自己的操作，不是管理端专属
    grant_menu(conn, row_id=DATA_MIGRATION_PK_BASE + 400_100, role_code='STAFF', menu_name='QueryWorkOrder')
    grant_menu(conn, row_id=DATA_MIGRATION_PK_BASE + 400_101, role_code='STAFF', menu_name='AddWorkOrder')


def downgrade() -> None:
    if not seeded_pk_mode():
        return
    conn = op.get_bind()
    for name in ('QueryWorkOrder', 'AddWorkOrder', 'PluginWorkOrder'):
        delete_by_key(conn, 'sys_menu', name=name)
