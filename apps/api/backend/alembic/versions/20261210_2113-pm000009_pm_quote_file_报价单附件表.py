"""新建 `pm_quote_file` 报价单附件表

Revision ID: pm000009
Revises: pm000008
Create Date: 2026-12-10 21:13:52.330373+08:00

报价单附件：字段对齐 `pm_si_file`（`id` / `quote_id` / `file_id` / `kind` / `name`），
`file_id` 指向 `sys_file`（文件本体走存储：本地 / 对象），`name` 是原始文件名快照。

- 表由 `create_all` 建过的时候不能再 `create_table`（同 `pm000004si` 的 `_has_table()`）
- `id` 显式 `autoincrement=False`：autogenerate 渲染不出模型侧的 Python 默认值，
  SQL Server 上会把雪花主键建成 IDENTITY（`alembic/AGENTS.md`）
"""

import sqlalchemy as sa

from alembic import op

import backend.common.model

# revision identifiers, used by Alembic.
revision = 'pm000009'
down_revision = 'pm000008'
branch_labels = None
depends_on = None


def _create_pm_quote_file() -> None:
    op.create_table(
        'pm_quote_file',
        sa.Column('id', sa.BigInteger(), autoincrement=False, nullable=False, comment='雪花算法主键 ID'),
        sa.Column('quote_id', sa.BigInteger(), nullable=False, comment='报价单 ID'),
        sa.Column('file_id', sa.BigInteger(), nullable=False, comment='文件 ID（sys_file）'),
        sa.Column(
            'kind',
            backend.common.model.UniversalStr(length=16),
            nullable=False,
            comment='附件类型（ATTACH 附件）',
        ),
        sa.Column('name', backend.common.model.UniversalStr(length=255), nullable=False, comment='原始文件名（快照）'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.Column(
            'deleted', sa.BigInteger(), server_default='0', nullable=False, comment='是否已删除（0：否；id：是）'
        ),
        sa.Column('deleted_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='删除时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BKK03 报价单附件',
    )
    op.create_index(op.f('ix_pm_quote_file_id'), 'pm_quote_file', ['id'], unique=True)
    op.create_index('ix_pm_quote_file_quote_id', 'pm_quote_file', ['quote_id'], unique=False)


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table('pm_quote_file'):
        _create_pm_quote_file()


def downgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table('pm_quote_file'):
        op.drop_index('ix_pm_quote_file_quote_id', table_name='pm_quote_file')
        op.drop_index(op.f('ix_pm_quote_file_id'), table_name='pm_quote_file')
        op.drop_table('pm_quote_file')
