"""pm 单据编号序列（`pm_doc_seq`）+ 30 行历史种子

Revision ID: pm000001seq
Revises: wir000000fileupload
Create Date: 2026-12-08 23:12:00

M1 的全部内容：一张表 + 一批种子 + **两条菜单（页面「单据编号」+ 按钮「查询」，带 `pm:docseq:list` 权限码）**。

30 行 = 5 个 DC × 2 个标段（MAIN / FITOUT）× 3 种单据（AUT / QIN / QTN）：

- `next_val` 的语义是「**下一个要发的号**」，所以 AUT 的种子 = 历史最大号 + 1
  （DC1 MAIN 历史 003 条 → 4）。差一就重发历史号或空一号，两种都不报错
- QIN / QTN 没有历史单，全部 1

⚠️ 表由 `create_all` 建过的时候不能再 `create_table`：开发环境的 lifespan 会对当前
模型跑 `create_all`，模型先落地、之后才跑这条迁移的库里表已经是目标结构了，
无条件建表会 `DuplicateTable`（同 `edaef4a6e19f` 的 `_has_table()`）。
新建的库（`fba init`）走 `create_all` + `stamp head`，根本不会执行到这里。

⚠️ `id` 必须显式写 `autoincrement=False`：autogenerate 渲染不出模型侧的 Python 默认值，
SQL Server 上会把雪花主键建成 IDENTITY，那张表在生产里一行都写不进去（`alembic/AGENTS.md`）。
"""

import sqlalchemy as sa

from alembic import op

import backend.common.model

from backend.utils.data_migration import add_menu, delete_by_key, insert_if_absent, seeded_pk_mode
from backend.utils.timezone import timezone

# revision identifiers, used by Alembic.
revision = 'pm000001seq'
down_revision = 'wir000000fileupload'
branch_labels = None
depends_on = None

#: 序列行种子。和 `plugin/pm/sql/*/init_snowflake.sql` 同一套 ID 与同一套值 ——
#: `fba init` 新建的库走 SQL，升级上来的库走这里，两条路收敛到同一份数据。
#: (id, project, dc, pack, doc_type, next_val, prefix)
_SEQ_ROWS = [
    (2049629108299000901, 'BKK03', 'DC1', 'MAIN', 'AUT', 4, 'BKK03-DC1-DRT-AUT'),
    (2049629108299000902, 'BKK03', 'DC1', 'MAIN', 'QIN', 1, 'BKK03-DC1-DRT-QIN'),
    (2049629108299000903, 'BKK03', 'DC1', 'MAIN', 'QTN', 1, 'BKK03-DC1-DRT-QTN'),
    (2049629108299000904, 'BKK03', 'DC1', 'FITOUT', 'AUT', 7, 'BKK03-DC1-FITOUT-DRT-AUT'),
    (2049629108299000905, 'BKK03', 'DC1', 'FITOUT', 'QIN', 1, 'BKK03-DC1-FITOUT-DRT-QIN'),
    (2049629108299000906, 'BKK03', 'DC1', 'FITOUT', 'QTN', 1, 'BKK03-DC1-FITOUT-DRT-QTN'),
    (2049629108299000907, 'BKK03', 'DC2', 'MAIN', 'AUT', 9, 'BKK03-DC2-DRT-AUT'),
    (2049629108299000908, 'BKK03', 'DC2', 'MAIN', 'QIN', 1, 'BKK03-DC2-DRT-QIN'),
    (2049629108299000909, 'BKK03', 'DC2', 'MAIN', 'QTN', 1, 'BKK03-DC2-DRT-QTN'),
    (2049629108299000910, 'BKK03', 'DC2', 'FITOUT', 'AUT', 1, 'BKK03-DC2-FITOUT-DRT-AUT'),
    (2049629108299000911, 'BKK03', 'DC2', 'FITOUT', 'QIN', 1, 'BKK03-DC2-FITOUT-DRT-QIN'),
    (2049629108299000912, 'BKK03', 'DC2', 'FITOUT', 'QTN', 1, 'BKK03-DC2-FITOUT-DRT-QTN'),
    (2049629108299000913, 'BKK03', 'DC3', 'MAIN', 'AUT', 3, 'BKK03-DC3-DRT-AUT'),
    (2049629108299000914, 'BKK03', 'DC3', 'MAIN', 'QIN', 1, 'BKK03-DC3-DRT-QIN'),
    (2049629108299000915, 'BKK03', 'DC3', 'MAIN', 'QTN', 1, 'BKK03-DC3-DRT-QTN'),
    (2049629108299000916, 'BKK03', 'DC3', 'FITOUT', 'AUT', 2, 'BKK03-DC3-FITOUT-DRT-AUT'),
    (2049629108299000917, 'BKK03', 'DC3', 'FITOUT', 'QIN', 1, 'BKK03-DC3-FITOUT-DRT-QIN'),
    (2049629108299000918, 'BKK03', 'DC3', 'FITOUT', 'QTN', 1, 'BKK03-DC3-FITOUT-DRT-QTN'),
    (2049629108299000919, 'BKK03', 'DC4', 'MAIN', 'AUT', 3, 'BKK03-DC4-DRT-AUT'),
    (2049629108299000920, 'BKK03', 'DC4', 'MAIN', 'QIN', 1, 'BKK03-DC4-DRT-QIN'),
    (2049629108299000921, 'BKK03', 'DC4', 'MAIN', 'QTN', 1, 'BKK03-DC4-DRT-QTN'),
    (2049629108299000922, 'BKK03', 'DC4', 'FITOUT', 'AUT', 1, 'BKK03-DC4-FITOUT-DRT-AUT'),
    (2049629108299000923, 'BKK03', 'DC4', 'FITOUT', 'QIN', 1, 'BKK03-DC4-FITOUT-DRT-QIN'),
    (2049629108299000924, 'BKK03', 'DC4', 'FITOUT', 'QTN', 1, 'BKK03-DC4-FITOUT-DRT-QTN'),
    (2049629108299000925, 'BKK03', 'DC5', 'MAIN', 'AUT', 1, 'BKK03-DC5-DRT-AUT'),
    (2049629108299000926, 'BKK03', 'DC5', 'MAIN', 'QIN', 1, 'BKK03-DC5-DRT-QIN'),
    (2049629108299000927, 'BKK03', 'DC5', 'MAIN', 'QTN', 1, 'BKK03-DC5-DRT-QTN'),
    (2049629108299000928, 'BKK03', 'DC5', 'FITOUT', 'AUT', 1, 'BKK03-DC5-FITOUT-DRT-AUT'),
    (2049629108299000929, 'BKK03', 'DC5', 'FITOUT', 'QIN', 1, 'BKK03-DC5-FITOUT-DRT-QIN'),
    (2049629108299000930, 'BKK03', 'DC5', 'FITOUT', 'QTN', 1, 'BKK03-DC5-FITOUT-DRT-QTN'),
]


#: 顶层「项目管理」目录 —— ID 照抄 `plugin/wir/sql/*/init_snowflake.sql`（WIR 建、共用，不 INSERT 不 DELETE）
_PROJECT_MENU = (2049629108299000110, 'Project', '项目管理', '/project', 'fe:folder', 0, None, 2, 1, None)

#: 和插件种子 SQL 里同一套 ID（7xx 段）：`fba init` 新建的库走 `init_snowflake.sql`，
#: 升级上来的库走这里，两条路收敛到同一份数据。
#: (menu_id, name, title, path, icon, menu_type, perms, sort, display, parent_name)
_MENUS = [
    _PROJECT_MENU,
    (2049629108299000701, 'PluginPmDocSeq', '单据编号', '/project/pm/doc-seq', 'fe:hash', 1, None, 4, 1, 'Project'),
    (2049629108299000702, 'QueryPmDocSeq', '查询', None, None, 2, 'pm:docseq:list', 0, 0, 'PluginPmDocSeq'),
]

#: `downgrade` 只删本插件自己的菜单 —— `Project` 是 WIR 建的和它共用的
_OWN_MENUS = _MENUS[1:]


def _has_table() -> bool:
    """表已经在了吗（`create_all` 先建过的话不能再建一次）"""
    return sa.inspect(op.get_bind()).has_table('pm_doc_seq')


def _create_table() -> None:
    op.create_table(
        'pm_doc_seq',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column('project', backend.common.model.UniversalStr(length=32), nullable=False, comment='项目代号（BKK03）'),
        sa.Column(
            'dc', backend.common.model.UniversalStr(length=16), nullable=False, comment='数据中心代号（DC1–DC5）'
        ),
        sa.Column(
            'pack', backend.common.model.UniversalStr(length=16), nullable=False, comment='标段（MAIN 主楼 / FITOUT）'
        ),
        sa.Column(
            'doc_type',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='单据类型（AUT 授权 / QIN 询价 / QTN 报价）',
        ),
        sa.Column(
            'prefix', backend.common.model.UniversalStr(length=64), nullable=False, comment='编号前缀（不含序号）'
        ),
        sa.Column('next_val', sa.Integer(), nullable=False, comment='下一个要发出的序号（001 起）'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project', 'dc', 'pack', 'doc_type', name='uk_pm_doc_seq_key'),
        comment='BKK03 单据编号序列',
    )
    op.create_index(op.f('ix_pm_doc_seq_id'), 'pm_doc_seq', ['id'], unique=True)


def upgrade() -> None:
    if not _has_table():
        _create_table()

    if not seeded_pk_mode():
        # 自增主键模式没有基础种子（同 `utils/data_migration.py: seeded_pk_mode` 的说明）
        return

    conn = op.get_bind()
    for row_id, project, dc, pack, doc_type, next_val, prefix in _SEQ_ROWS:
        insert_if_absent(
            conn,
            'pm_doc_seq',
            {'project': project, 'dc': dc, 'pack': pack, 'doc_type': doc_type},
            {
                'id': row_id,
                'next_val': next_val,
                'prefix': prefix,
                'deleted': 0,
                'created_time': timezone.now(),
            },
        )

    # 菜单：`Project` 是 WIR 建的、共用，这里只幂等挂自己的两条子菜单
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
        # 倒序删：先按钮后页面，否则子项变孤儿被提到侧边栏根上。
        # `Project` 刻意不删 —— 它是 WIR 建的和本插件共用的顶层目录
        for menu in reversed(_OWN_MENUS):
            delete_by_key(conn, 'sys_menu', name=menu[1])

    if not _has_table():
        return
    op.drop_index(op.f('ix_pm_doc_seq_id'), table_name='pm_doc_seq')
    op.drop_table('pm_doc_seq')
