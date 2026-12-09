"""新建 `pm_quote` / `pm_quote_item` / `pm_work_item` + 菜单 005xx

Revision ID: pm000005quote
Revises: pm000004si
Create Date: 2026-12-09 20:00:00

M4（报入报价）的表 + 菜单。`pm_quote` 一张表同时承载报入（IN）/ 报出（OUT），本迁移建全表，
但 M4 只实现 IN（报出 / generate-out / send 属 M5）。`pm_work_item` 是工作量主数据，M4 只建表，
不实现 CRUD（工作量匹配属后续里程碑），所以 006xx（工作量表）菜单**不**在本迁移加 —— 页还没做。

- 表由 `create_all` 建过的时候不能再 `create_table`（同 `pm000001seq` 的 `_has_table()`）
- `id` 显式 `autoincrement=False`：autogenerate 渲染不出模型侧的 Python 默认值，SQL Server 上
  会把雪花主键建成 IDENTITY（`alembic/AGENTS.md`）
- `pm_quote_item` 的唯一键 `(quote_id, item_type, material_id, work_item_id, deleted)` 里
  `material_id` / `work_item_id` 都可空，SQL Server 的 UNIQUE 认为多个 NULL 相等 —— 那里改用
  `material_id IS NOT NULL` 的筛选唯一索引（同 `pm000002materialcode` 的 `_has_code_unique`）
- 菜单挂在**已存在**的「项目管理」目录（`Project`）下，`add_menu` 按 `name` 幂等；
  `Project` 是 WIR 建的、共用，不 INSERT 不 DELETE
- 每个 `RequestPermission('pm:quote:*')` 都有对应种子菜单带该码（`test_permission_codes` 对账）
"""

import sqlalchemy as sa

from alembic import op

import backend.common.model

from backend.utils.data_migration import add_menu, delete_by_key, seeded_pk_mode

# revision identifiers, used by Alembic.
revision = 'pm000005quote'
down_revision = 'pm000004si'
branch_labels = None
depends_on = None

#: 和插件种子 SQL 里同一套 ID：`fba init` 新建的库走 `init_snowflake.sql`，
#: 升级上来的库走这里，两条路收敛到同一份数据。
#: 🔴 005xx 段从 **502** 起：00501 已被 M2 的「查看价格」（`ViewPmMaterialPrice`）占用。
#: (menu_id, name, title, path, icon, menu_type, perms, sort, display, parent_name)
_MENUS = [
    # 005xx —— 报价单页 + 五个按钮（list / add / edit / del / export）
    (2049629108299000502, 'PluginPmQuote', '报价单', '/project/pm/quote-in', 'fe:clipboard', 1, None, 3, 1, 'Project'),
    (2049629108299000503, 'QueryPmQuote', '查询', None, None, 2, 'pm:quote:list', 0, 0, 'PluginPmQuote'),
    (2049629108299000504, 'AddPmQuote', '发起/上传', None, None, 2, 'pm:quote:add', 1, 0, 'PluginPmQuote'),
    (2049629108299000505, 'EditPmQuote', '编辑/确认', None, None, 2, 'pm:quote:edit', 2, 0, 'PluginPmQuote'),
    (2049629108299000506, 'DeletePmQuote', '删除', None, None, 2, 'pm:quote:del', 3, 0, 'PluginPmQuote'),
    (2049629108299000507, 'ExportPmQuote', '导出', None, None, 2, 'pm:quote:export', 4, 0, 'PluginPmQuote'),
]

_QUOTE_ITEM_UNIQUE = 'uk_pm_quote_item'


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _create_pm_quote() -> None:
    op.create_table(
        'pm_quote',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column(
            'direction',
            backend.common.model.UniversalStr(length=8),
            nullable=False,
            comment='方向（IN 报入 / OUT 报出）',
        ),
        sa.Column('dc', backend.common.model.UniversalStr(length=8), nullable=False, comment='数据中心代号（DC1–DC5）'),
        sa.Column(
            'pack', backend.common.model.UniversalStr(length=16), nullable=False, comment='标段（MAIN 主楼 / FITOUT）'
        ),
        sa.Column('quote_no', backend.common.model.UniversalStr(length=64), nullable=False, comment='报价单编号'),
        sa.Column(
            'in_no', backend.common.model.UniversalStr(length=64), nullable=True, comment='对方编号（仅报入，可空）'
        ),
        sa.Column('si_id', sa.BigInteger(), nullable=True, comment='关联 SI 指令单 ID'),
        sa.Column('party_id', sa.BigInteger(), nullable=True, comment='往来单位 ID'),
        sa.Column(
            'status',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='状态（DRAFT 草稿 / CONFIRMED 已确认 / SENT 已发送 / CLOSED 已归档）',
        ),
        sa.Column(
            'currency',
            backend.common.model.UniversalStr(length=8),
            server_default='RMB',
            nullable=False,
            comment='币种',
        ),
        sa.Column('total_amount', sa.Numeric(14, 4), nullable=True, comment='汇总金额（后端算）'),
        sa.Column('confirmed_by', backend.common.model.UniversalStr(length=64), nullable=True, comment='确认人'),
        sa.Column('confirmed_at', backend.common.model.TimeZone(timezone=True), nullable=True, comment='确认时间'),
        sa.Column('sent_at', backend.common.model.TimeZone(timezone=True), nullable=True, comment='发送时间'),
        sa.Column('remark', backend.common.model.UniversalStr(length=256), nullable=True, comment='备注'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('quote_no', 'deleted', name='uk_pm_quote_no_deleted'),
        comment='BKK03 报价单（报入 / 报出）',
    )
    op.create_index(op.f('ix_pm_quote_id'), 'pm_quote', ['id'], unique=True)
    op.create_index(
        'ix_pm_quote_direction_dc_pack_status', 'pm_quote', ['direction', 'dc', 'pack', 'status'], unique=False
    )


def _create_pm_quote_item() -> None:
    op.create_table(
        'pm_quote_item',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column('quote_id', sa.BigInteger(), nullable=False, comment='报价单 ID'),
        sa.Column('line_no', sa.Integer(), nullable=False, comment='行号'),
        sa.Column(
            'name_snapshot', backend.common.model.UniversalStr(length=256), nullable=False, comment='名称（快照）'
        ),
        sa.Column(
            'item_type',
            backend.common.model.UniversalStr(length=16),
            nullable=True,
            comment='类型（MATERIAL 材料 / WORK 工作量；空=待确认）',
        ),
        sa.Column('material_id', sa.BigInteger(), nullable=True, comment='材料 ID'),
        sa.Column('work_item_id', sa.BigInteger(), nullable=True, comment='工作量项 ID'),
        sa.Column(
            'code_snapshot', backend.common.model.UniversalStr(length=16), nullable=True, comment='材料编号（快照）'
        ),
        sa.Column('spec_snapshot', backend.common.model.UniversalText(), nullable=True, comment='规格（快照）'),
        sa.Column(
            'brand_snapshot', backend.common.model.UniversalStr(length=64), nullable=True, comment='品牌（快照）'
        ),
        sa.Column('unit', backend.common.model.UniversalStr(length=32), nullable=True, comment='单位（快照）'),
        sa.Column('qty', sa.Numeric(14, 4), nullable=True, comment='数量'),
        sa.Column('unit_price', sa.Numeric(14, 4), nullable=True, comment='单价'),
        sa.Column('amount', sa.Numeric(14, 4), nullable=True, comment='金额（后端算）'),
        sa.Column('merge_note', backend.common.model.UniversalStr(length=512), nullable=True, comment='合并说明'),
        sa.Column('in_price_snapshot', sa.Numeric(14, 4), nullable=True, comment='报入价（快照）'),
        sa.Column('source_item_id', sa.BigInteger(), nullable=True, comment='来源行 ID（报出引用报入行）'),
        sa.Column('price_changed', sa.Boolean(), nullable=False, comment='是否手工调价'),
        sa.Column(
            'match_state',
            backend.common.model.UniversalStr(length=16),
            nullable=True,
            comment='匹配状态（MATCHED / NO_MATERIAL / PRICE_UPDATE / PRICE_CONFLICT）',
        ),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BKK03 报价单行（材料 / 工作量）',
    )
    op.create_index(op.f('ix_pm_quote_item_id'), 'pm_quote_item', ['id'], unique=True)
    op.create_index('ix_pm_quote_item_quote_id', 'pm_quote_item', ['quote_id'], unique=False)
    _create_quote_item_unique()


def _create_quote_item_unique() -> None:
    """`pm_quote_item` 的唯一键。SQL Server 用筛选索引（material_id IS NOT NULL），其余用唯一约束。"""
    if op.get_bind().dialect.name == 'mssql':
        op.create_index(
            _QUOTE_ITEM_UNIQUE,
            'pm_quote_item',
            ['quote_id', 'item_type', 'material_id', 'deleted'],
            unique=True,
            mssql_where=sa.text('material_id IS NOT NULL'),
        )
    else:
        op.create_unique_constraint(
            _QUOTE_ITEM_UNIQUE,
            'pm_quote_item',
            ['quote_id', 'item_type', 'material_id', 'work_item_id', 'deleted'],
        )


def _create_pm_work_item() -> None:
    op.create_table(
        'pm_work_item',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column('dc', backend.common.model.UniversalStr(length=8), nullable=False, comment='数据中心代号（DC1–DC5）'),
        sa.Column(
            'discipline',
            backend.common.model.UniversalStr(length=64),
            nullable=False,
            comment='专业（电气 / 给排水 / 弱电…）',
        ),
        sa.Column('name_cn', backend.common.model.UniversalStr(length=128), nullable=False, comment='中文名'),
        sa.Column(
            'code', backend.common.model.UniversalStr(length=16), nullable=True, comment='工作量项编号（WK-001）'
        ),
        sa.Column('name_en', backend.common.model.UniversalStr(length=256), nullable=True, comment='英文名'),
        sa.Column('unit', backend.common.model.UniversalStr(length=32), nullable=True, comment='单位'),
        sa.Column('qty', sa.Numeric(14, 4), nullable=True, comment='数量'),
        sa.Column('in_price', sa.Numeric(14, 4), nullable=True, comment='报入价'),
        sa.Column('out_price', sa.Numeric(14, 4), nullable=True, comment='报出价'),
        sa.Column('remark', backend.common.model.UniversalStr(length=256), nullable=True, comment='备注'),
        sa.Column('active', sa.Boolean(), nullable=False, comment='是否启用'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code', 'deleted', name='uk_pm_work_item_code_deleted'),
        comment='BKK03 工作量项',
    )
    op.create_index(op.f('ix_pm_work_item_id'), 'pm_work_item', ['id'], unique=True)


def _drop_quote_item_unique() -> None:
    if op.get_bind().dialect.name == 'mssql':
        op.drop_index(_QUOTE_ITEM_UNIQUE, table_name='pm_quote_item')
    else:
        op.drop_constraint(_QUOTE_ITEM_UNIQUE, 'pm_quote_item', type_='unique')


def upgrade() -> None:
    if not _has_table('pm_quote'):
        _create_pm_quote()
    if not _has_table('pm_quote_item'):
        _create_pm_quote_item()
    if not _has_table('pm_work_item'):
        _create_pm_work_item()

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

    if _has_table('pm_quote_item'):
        _drop_quote_item_unique()
        op.drop_index('ix_pm_quote_item_quote_id', table_name='pm_quote_item')
        op.drop_index(op.f('ix_pm_quote_item_id'), table_name='pm_quote_item')
        op.drop_table('pm_quote_item')
    if _has_table('pm_work_item'):
        op.drop_index(op.f('ix_pm_work_item_id'), table_name='pm_work_item')
        op.drop_table('pm_work_item')
    if _has_table('pm_quote'):
        op.drop_index('ix_pm_quote_direction_dc_pack_status', table_name='pm_quote')
        op.drop_index(op.f('ix_pm_quote_id'), table_name='pm_quote')
        op.drop_table('pm_quote')
