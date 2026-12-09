"""新建 `pm_si` / `pm_si_file` / `pm_party` / `pm_mail_log` + 菜单 004xx / 007xx

Revision ID: pm000004si
Revises: pm000003pricehistory
Create Date: 2026-12-09 16:00:00

M3 的全部内容：四张表 + 指令单（004xx）/ 往来单位与邮件日志（007xx）菜单。

⚠️ 「历史 SI 已用号写进 `pm_doc_seq`」这一步**在 M1 的 `pm000001seq` 已经完成**（30 行
DC1–DC5 × MAIN/FITOUT × AUT/QIN/QTN 的种子，AUT 的 `next_val` = 历史最大号 + 1），
本迁移不重复灌 —— 重复执行反而会把计数器往回改。

- 表由 `create_all` 建过的时候不能再 `create_table`（同 `pm000001seq` 的 `_has_table()`）
- `id` 显式 `autoincrement=False`：autogenerate 渲染不出模型侧的 Python 默认值，
  SQL Server 上会把雪花主键建成 IDENTITY（`alembic/AGENTS.md`）
- 菜单挂在**已存在**的「项目管理」目录（`Project`）下，`add_menu` 按 `name` 幂等；
  `Project` 是 WIR 建的、共用，不 INSERT 不 DELETE
- 每个 `RequestPermission('pm:xxx')` 都有对应种子菜单带该码（`test_permission_codes` 对账）
"""

import sqlalchemy as sa

from alembic import op

import backend.common.model

from backend.utils.data_migration import add_menu, delete_by_key, seeded_pk_mode

# revision identifiers, used by Alembic.
revision = 'pm000004si'
down_revision = 'pm000003pricehistory'
branch_labels = None
depends_on = None

#: 和插件种子 SQL 里同一套 ID：`fba init` 新建的库走 `init_snowflake.sql`，
#: 升级上来的库走这里，两条路收敛到同一份数据。
#: (menu_id, name, title, path, icon, menu_type, perms, sort, display, parent_name)
_MENUS = [
    # 004xx —— 指令单页 + 五个按钮（list / add / edit / del / send）
    (2049629108299000401, 'PluginPmSi', '指令单', '/project/pm/si', 'fe:file-text', 1, None, 2, 1, 'Project'),
    (2049629108299000402, 'QueryPmSi', '查询', None, None, 2, 'pm:si:list', 0, 0, 'PluginPmSi'),
    (2049629108299000403, 'AddPmSi', '发起', None, None, 2, 'pm:si:add', 1, 0, 'PluginPmSi'),
    (2049629108299000404, 'EditPmSi', '编辑', None, None, 2, 'pm:si:edit', 2, 0, 'PluginPmSi'),
    (2049629108299000405, 'DeletePmSi', '删除', None, None, 2, 'pm:si:del', 3, 0, 'PluginPmSi'),
    (2049629108299000406, 'SendPmSi', '确认/发送', None, None, 2, 'pm:si:send', 4, 0, 'PluginPmSi'),
    # 007xx —— 往来单位（703–707）+ 邮件日志（708–710）
    (2049629108299000703, 'PluginPmParty', '往来单位', '/project/pm/parties', 'fe:users', 1, None, 5, 1, 'Project'),
    (2049629108299000704, 'QueryPmParty', '查询', None, None, 2, 'pm:party:list', 0, 0, 'PluginPmParty'),
    (2049629108299000705, 'AddPmParty', '新增', None, None, 2, 'pm:party:add', 1, 0, 'PluginPmParty'),
    (2049629108299000706, 'EditPmParty', '编辑', None, None, 2, 'pm:party:edit', 2, 0, 'PluginPmParty'),
    (2049629108299000707, 'DeletePmParty', '删除', None, None, 2, 'pm:party:del', 3, 0, 'PluginPmParty'),
    (2049629108299000708, 'PluginPmMail', '邮件日志', '/project/pm/mails', 'fe:mail', 1, None, 6, 1, 'Project'),
    (2049629108299000709, 'QueryPmMail', '查询', None, None, 2, 'pm:mail:list', 0, 0, 'PluginPmMail'),
    (2049629108299000710, 'TestPmMail', '测试', None, None, 2, 'pm:mail:test', 1, 0, 'PluginPmMail'),
]


def _create_pm_si() -> None:
    op.create_table(
        'pm_si',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column('dc', backend.common.model.UniversalStr(length=8), nullable=False, comment='数据中心代号（DC1–DC5）'),
        sa.Column(
            'pack',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='标段（MAIN 主楼 / FITOUT）',
        ),
        sa.Column('si_no', backend.common.model.UniversalStr(length=64), nullable=False, comment='指令单编号'),
        sa.Column('title', backend.common.model.UniversalStr(length=256), nullable=False, comment='指令标题'),
        sa.Column('content', backend.common.model.UniversalText(), nullable=True, comment='指令内容'),
        sa.Column(
            'status',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='状态（DRAFT 草稿 / ISSUED 已发出 / CLOSED 已归档）',
        ),
        sa.Column('issued_by', backend.common.model.UniversalStr(length=128), nullable=True, comment='发出方'),
        sa.Column('issued_date', backend.common.model.TimeZone(timezone=True), nullable=True, comment='收到日期'),
        sa.Column('reply_due', backend.common.model.TimeZone(timezone=True), nullable=True, comment='要求完成时间'),
        sa.Column('confirmed_by', backend.common.model.UniversalStr(length=64), nullable=True, comment='确认人'),
        sa.Column('confirmed_at', backend.common.model.TimeZone(timezone=True), nullable=True, comment='确认时间'),
        sa.Column('sent_at', backend.common.model.TimeZone(timezone=True), nullable=True, comment='发送时间'),
        sa.Column('archived', sa.Boolean(), nullable=False, comment='是否归档'),
        sa.Column('remark', backend.common.model.UniversalStr(length=256), nullable=True, comment='备注'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('si_no', 'deleted', name='uk_pm_si_no_deleted'),
        comment='BKK03 SI 指令单',
    )
    op.create_index(op.f('ix_pm_si_id'), 'pm_si', ['id'], unique=True)
    op.create_index('ix_pm_si_dc_pack_status', 'pm_si', ['dc', 'pack', 'status'], unique=False)


def _create_pm_si_file() -> None:
    op.create_table(
        'pm_si_file',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column('si_id', sa.BigInteger(), nullable=False, comment='SI 指令单 ID'),
        sa.Column('file_id', sa.BigInteger(), nullable=False, comment='文件 ID（sys_file）'),
        sa.Column(
            'kind',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='附件类型（ORDER 指令正文 / ATTACH 附件 / REPLY 回函）',
        ),
        sa.Column('name', backend.common.model.UniversalStr(length=255), nullable=False, comment='原始文件名（快照）'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BKK03 SI 指令单附件',
    )
    op.create_index(op.f('ix_pm_si_file_id'), 'pm_si_file', ['id'], unique=True)
    op.create_index('ix_pm_si_file_si_id', 'pm_si_file', ['si_id'], unique=False)


def _create_pm_party() -> None:
    op.create_table(
        'pm_party',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column('name', backend.common.model.UniversalStr(length=128), nullable=False, comment='单位名称'),
        sa.Column(
            'role',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='角色（SUBCON 分包 / CONSULTANT 顾问 / OWNER 业主 / OTHER 其他）',
        ),
        sa.Column('contact', backend.common.model.UniversalStr(length=64), nullable=True, comment='联系人'),
        sa.Column('email', backend.common.model.UniversalText(), nullable=True, comment='收件邮箱（多行）'),
        sa.Column('cc', backend.common.model.UniversalStr(length=256), nullable=True, comment='抄送邮箱'),
        sa.Column('active', sa.Boolean(), nullable=False, comment='是否启用'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name', 'deleted', name='uk_pm_party_name_deleted'),
        comment='BKK03 往来单位',
    )
    op.create_index(op.f('ix_pm_party_id'), 'pm_party', ['id'], unique=True)


def _create_pm_mail_log() -> None:
    op.create_table(
        'pm_mail_log',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column(
            'biz_type',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='业务类型（SI / QUOTE）',
        ),
        sa.Column('biz_id', sa.BigInteger(), nullable=True, comment='业务对象 ID'),
        sa.Column('biz_no', backend.common.model.UniversalStr(length=64), nullable=True, comment='业务单号'),
        sa.Column('to_addrs', backend.common.model.UniversalText(), nullable=True, comment='收件人（多个逗号分隔）'),
        sa.Column(
            'cc_addrs',
            backend.common.model.UniversalStr(length=512),
            nullable=True,
            comment='抄送（多个逗号分隔）',
        ),
        sa.Column('subject', backend.common.model.UniversalStr(length=256), nullable=True, comment='邮件主题'),
        sa.Column('file_id', sa.BigInteger(), nullable=True, comment='附件文件 ID（sys_file）'),
        sa.Column(
            'result',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='发送结果（OK 成功 / FAIL 失败）',
        ),
        sa.Column('error', backend.common.model.UniversalText(), nullable=True, comment='失败原因'),
        sa.Column('sent_at', backend.common.model.TimeZone(timezone=True), nullable=True, comment='发送时间'),
        sa.Column('operator_id', sa.BigInteger(), nullable=True, comment='操作人 ID'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BKK03 邮件日志',
    )
    op.create_index(op.f('ix_pm_mail_log_id'), 'pm_mail_log', ['id'], unique=True)
    op.create_index('ix_pm_mail_log_biz', 'pm_mail_log', ['biz_type', 'biz_id'], unique=False)


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table('pm_si'):
        _create_pm_si()
    if not sa.inspect(bind).has_table('pm_si_file'):
        _create_pm_si_file()
    if not sa.inspect(bind).has_table('pm_party'):
        _create_pm_party()
    if not sa.inspect(bind).has_table('pm_mail_log'):
        _create_pm_mail_log()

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

    bind = op.get_bind()
    if sa.inspect(bind).has_table('pm_mail_log'):
        op.drop_index('ix_pm_mail_log_biz', table_name='pm_mail_log')
        op.drop_index(op.f('ix_pm_mail_log_id'), table_name='pm_mail_log')
        op.drop_table('pm_mail_log')
    if sa.inspect(bind).has_table('pm_party'):
        op.drop_index(op.f('ix_pm_party_id'), table_name='pm_party')
        op.drop_table('pm_party')
    if sa.inspect(bind).has_table('pm_si_file'):
        op.drop_index('ix_pm_si_file_si_id', table_name='pm_si_file')
        op.drop_index(op.f('ix_pm_si_file_id'), table_name='pm_si_file')
        op.drop_table('pm_si_file')
    if sa.inspect(bind).has_table('pm_si'):
        op.drop_index('ix_pm_si_dc_pack_status', table_name='pm_si')
        op.drop_index(op.f('ix_pm_si_id'), table_name='pm_si')
        op.drop_table('pm_si')
