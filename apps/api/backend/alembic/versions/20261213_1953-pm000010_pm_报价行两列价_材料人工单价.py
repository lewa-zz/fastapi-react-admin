"""pm_quote_item 加两列价（材料单价 + 人工单价）与人工侧快照 / 加价 / 匹配列

Revision ID: pm000010
Revises: pm000009
Create Date: 2026-12-13 19:53:14+08:00

报价行从「单一综合单价」拆成「材料单价 + 人工单价」两列（M5.2 方案二）：
- `unit_price` 保留，语义改为综合单价 = 材料 + 人工（后端算）
- `amount` = qty × unit_price（后端算）
- `match_state` 继续表示**材料**匹配状态，新增 `labor_match_state` 表示**人工**匹配状态
- `markup_rate` 保留为**材料**加价率，新增 `labor_markup_rate` 人工加价率
- 新增 `labor_in_price_snapshot` 与现有 `in_price_snapshot`（材料报入价快照）对称

存量回填（迁移必须在已有数据的库上安全，不许假设表是空的）：
- `material_unit_price = unit_price`（旧综合价全归材料列）
- `labor_unit_price = 0`
- `labor_match_state` / `labor_in_price_snapshot` / `labor_markup_rate` 保持 NULL
"""

import sqlalchemy as sa

from alembic import op

import backend.common.model

# revision identifiers, used by Alembic.
revision = 'pm000010'
down_revision = 'pm000009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'pm_quote_item', sa.Column('material_unit_price', sa.Numeric(14, 4), nullable=True, comment='材料单价')
    )
    op.add_column('pm_quote_item', sa.Column('labor_unit_price', sa.Numeric(14, 4), nullable=True, comment='人工单价'))
    op.add_column(
        'pm_quote_item',
        sa.Column(
            'labor_match_state',
            backend.common.model.UniversalStr(length=16),
            nullable=True,
            comment='人工匹配状态（MATCHED / NO_MATERIAL / PRICE_UPDATE / PRICE_CONFLICT）',
        ),
    )
    op.add_column(
        'pm_quote_item',
        sa.Column('labor_in_price_snapshot', sa.Numeric(14, 4), nullable=True, comment='人工报入价快照'),
    )
    op.add_column(
        'pm_quote_item',
        sa.Column('labor_markup_rate', sa.Numeric(14, 4), nullable=True, comment='人工加价率（%，空=未配置）'),
    )

    # 存量回填：旧综合价全归材料列，人工列填 0（其余三列保持 NULL）
    op.execute('UPDATE pm_quote_item SET material_unit_price = unit_price, labor_unit_price = 0')


def downgrade() -> None:
    op.drop_column('pm_quote_item', 'labor_markup_rate')
    op.drop_column('pm_quote_item', 'labor_in_price_snapshot')
    op.drop_column('pm_quote_item', 'labor_match_state')
    op.drop_column('pm_quote_item', 'labor_unit_price')
    op.drop_column('pm_quote_item', 'material_unit_price')
