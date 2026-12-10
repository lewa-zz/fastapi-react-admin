"""pm000008 pm_si 加 issued_no 发出方编号

Revision ID: pm000008
Revises: pm000007
Create Date: 2026-12-10 21:12:29.926264+08:00

`pm_si` 加 `issued_no`（发出方编号，可空，`UniversalStr(64)`，对齐 `si_no` 的 64 长度）。
放在 `issued_by` 附近，与 `si_no` 同样长度的「对方单据编号」语义。

幂等：加列前先过 inspector（开发环境 lifespan 对当前模型跑过 `create_all`，列可能已经在）。
"""

import sqlalchemy as sa

from alembic import op

import backend.common.model

# revision identifiers, used by Alembic.
revision = 'pm000008'
down_revision = 'pm000007'
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if 'issued_no' not in _columns('pm_si'):
        op.add_column(
            'pm_si',
            sa.Column('issued_no', backend.common.model.UniversalStr(length=64), nullable=True, comment='发出方编号'),
        )


def downgrade() -> None:
    if 'issued_no' in _columns('pm_si'):
        op.drop_column('pm_si', 'issued_no')
