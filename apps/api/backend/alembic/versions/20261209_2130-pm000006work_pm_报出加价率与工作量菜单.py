"""pm_quote_item 加 `markup_rate`（报出加价率）+ 菜单 00508（报出报价）/ 006xx（工作量表）

Revision ID: pm000006work
Revises: pm000005quote
Create Date: 2026-12-09 21:30:00

M5：报出报价单（OUT）+ 工作量主数据（CRUD）。本迁移做两件事：

1. `pm_quote_item` 加 `markup_rate`（`Numeric(14, 4)`，可空）。NULL = 加价率未配置（按 0% 生成，
   显式标「未配置」，和「配置了 0%」区分开）；`15.0000` = 加价 15%。
2. 菜单：
   - `00508` 报出报价页（`PluginPmQuoteOut`），复用 `pm:quote:*` 权限码（不加按钮子菜单）。
   - `006xx` 工作量表页 + 四个按钮（`pm:work:list/add/edit/del`）。

纪律：
- 加列幂等（`_columns()`）：开发环境 lifespan 对当前模型跑过 `create_all`，列可能已在
  （同 `pm000002materialcode`）。
- 菜单挂**已存在**的「项目管理」目录（`Project`），`add_menu` 按 `name` 幂等；不 INSERT 不 DELETE。
- 每个 `RequestPermission('pm:work:*')` 都有对应种子菜单带该码（`test_permission_codes` 对账）。
"""

import sqlalchemy as sa

from alembic import op

from backend.utils.data_migration import add_menu, delete_by_key, seeded_pk_mode

# revision identifiers, used by Alembic.
revision = 'pm000006work'
down_revision = 'pm000005quote'
branch_labels = None
depends_on = None

#: (menu_id, name, title, path, icon, menu_type, perms, sort, display, parent_name)
#: 00508 —— 报出报价页（复用 pm:quote:* 权限码，不另加按钮）
#: 006xx —— 工作量表页 + 四个按钮（list / add / edit / del）
_MENUS = [
    (2049629108299000508, 'PluginPmQuoteOut', '报出报价', '/project/pm/quote-out', 'fe:send', 1, None, 4, 1, 'Project'),
    (2049629108299000601, 'PluginPmWork', '工作量表', '/project/pm/work-items', 'fe:list', 1, None, 7, 1, 'Project'),
    (2049629108299000602, 'QueryPmWork', '查询', None, None, 2, 'pm:work:list', 0, 0, 'PluginPmWork'),
    (2049629108299000603, 'AddPmWork', '新增', None, None, 2, 'pm:work:add', 1, 0, 'PluginPmWork'),
    (2049629108299000604, 'EditPmWork', '编辑', None, None, 2, 'pm:work:edit', 2, 0, 'PluginPmWork'),
    (2049629108299000605, 'DeletePmWork', '删除', None, None, 2, 'pm:work:del', 3, 0, 'PluginPmWork'),
]

_TABLE = 'pm_quote_item'


def _columns() -> set[str]:
    """现有列名集合（用 inspector，五种方言变体都要能跑）。"""
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(_TABLE)}


def upgrade() -> None:
    if 'markup_rate' not in _columns():
        op.add_column(
            _TABLE,
            sa.Column(
                'markup_rate',
                sa.Numeric(14, 4),
                nullable=True,
                comment='加价率（%，空=未配置）',
            ),
        )

    if not seeded_pk_mode():
        # 自增主键模式没有基础种子（同 `utils/data_migration.py: seeded_pk_mode` 的说明）
        return

    conn = op.get_bind()
    for (
        menu_id,
        name,
        title,
        path,
        icon,
        menu_type,
        perms,
        sort,
        display,
        parent,
    ) in _MENUS:
        add_menu(
            conn,
            menu_id=menu_id,
            name=name,
            title=title,
            path=path,
            perms=perms,
            icon=icon,
            menu_type=menu_type,
            sort=sort,
            display=display,
            parent_name=parent,
        )


def downgrade() -> None:
    if seeded_pk_mode():
        conn = op.get_bind()
        # 倒序删：先按钮后页面，否则子项变孤儿被提到侧边栏根上
        for menu in reversed(_MENUS):
            delete_by_key(conn, 'sys_menu', name=menu[1])

    if 'markup_rate' in _columns():
        op.drop_column(_TABLE, 'markup_rate')
