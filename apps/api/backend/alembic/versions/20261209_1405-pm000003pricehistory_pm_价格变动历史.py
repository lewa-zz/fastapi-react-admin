"""新建 `pm_price_history` 表 + `pm:price:view` 权限码的种子菜单

Revision ID: pm000003pricehistory
Revises: pm000002materialcode
Create Date: 2026-12-09 14:00:00

M2 的第二刀：价格变动历史表（append-only，记录每次改价的 old/new/来源/操作人），
外加「查看价格」按钮菜单带 `pm:price:view` 权限码（金额可见性：无此码时材料接口的
价格字段返回 null，方案 §6）。

- 表由 `create_all` 建过的时候不能再 `create_table`（同 `pm000001seq` 的 `_has_table()`）
- `id` 显式 `autoincrement=False`：autogenerate 渲染不出模型侧的 Python 默认值，
  SQL Server 上会把雪花主键建成 IDENTITY（`alembic/AGENTS.md`）
- 菜单挂在**已存在**的「材料」页（`PluginPmMaterial`）下，`add_menu` 按 `name` 幂等；
  `Project` 是 WIR 建的、共用，不 INSERT 不 DELETE
"""

import sqlalchemy as sa

from alembic import op

import backend.common.model

from backend.utils.data_migration import add_menu, delete_by_key, seeded_pk_mode

# revision identifiers, used by Alembic.
revision = 'pm000003pricehistory'
down_revision = 'pm000002materialcode'
branch_labels = None
depends_on = None

#: 和插件种子 SQL 里同一套 ID：`fba init` 新建的库走 `init_snowflake.sql`，
#: 升级上来的库走这里，两条路收敛到同一份数据。
#: (menu_id, name, title, path, icon, menu_type, perms, sort, display, parent_name)
_MENUS = [
    (2049629108299000501, 'ViewPmMaterialPrice', '查看价格', None, None, 2, 'pm:price:view', 6, 0, 'PluginPmMaterial'),
]


def _has_table() -> bool:
    """表已经在了吗（`create_all` 先建过的话不能再建一次）"""
    return sa.inspect(op.get_bind()).has_table('pm_price_history')


def _create_table() -> None:
    op.create_table(
        'pm_price_history',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column('material_id', sa.BigInteger(), nullable=False, comment='材料 ID'),
        sa.Column(
            'field',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='价格字段（market_price|in_price|out_price|price）',
        ),
        sa.Column(
            'source_type',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='来源类型（QUOTE|SUBCON|MARKET|CONTRACT|MANUAL）',
        ),
        sa.Column(
            'material_code',
            backend.common.model.UniversalStr(length=16),
            nullable=True,
            comment='材料编号（快照）',
        ),
        sa.Column('old_value', sa.Numeric(precision=14, scale=4), nullable=True, comment='改前价格'),
        sa.Column('new_value', sa.Numeric(precision=14, scale=4), nullable=True, comment='改后价格'),
        sa.Column('source_no', backend.common.model.UniversalStr(length=64), nullable=True, comment='来源单号'),
        sa.Column('source_id', sa.BigInteger(), nullable=True, comment='来源行 ID'),
        sa.Column(
            'dc',
            backend.common.model.UniversalStr(length=8),
            nullable=True,
            comment='数据中心代号（DC1–DC5，可空）',
        ),
        sa.Column('operator_id', sa.BigInteger(), nullable=True, comment='操作人 ID'),
        sa.Column('operator_name', backend.common.model.UniversalStr(length=64), nullable=True, comment='操作人姓名'),
        sa.Column('remark', backend.common.model.UniversalStr(length=256), nullable=True, comment='备注'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BKK03 材料价格变动历史',
    )
    op.create_index(op.f('ix_pm_price_history_id'), 'pm_price_history', ['id'], unique=True)
    op.create_index(op.f('ix_pm_price_history_material_id'), 'pm_price_history', ['material_id'], unique=False)
    op.create_index('ix_pm_price_history_material_id_id', 'pm_price_history', ['material_id', 'id'], unique=False)


def upgrade() -> None:
    if not _has_table():
        _create_table()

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
        # 只删本迁移自己挂的按钮菜单；`PluginPmMaterial` 是材料插件建的、共用
        for menu in reversed(_MENUS):
            delete_by_key(conn, 'sys_menu', name=menu[1])

    if not _has_table():
        return
    op.drop_index('ix_pm_price_history_material_id_id', table_name='pm_price_history')
    op.drop_index(op.f('ix_pm_price_history_material_id'), table_name='pm_price_history')
    op.drop_index(op.f('ix_pm_price_history_id'), table_name='pm_price_history')
    op.drop_table('pm_price_history')
