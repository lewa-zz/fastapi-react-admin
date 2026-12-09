"""pm_material 加 `code` / `price_source` + 数据迁移回填 `MAT-001…MAT-100` + 唯一索引

Revision ID: pm000002materialcode
Revises: pm000001seq
Create Date: 2026-12-09 14:00:00

M2 的第一刀：给材料主数据补上编号与「当前价格来源」两列，并给历史 100 条
（`source_id` 1..100）按 `source_id` 排序回填 `MAT-001…MAT-100`（方案 §8）。

- `code` 可空（手工新增的材料没有编号，后续接 101 起的生成器落上），唯一
  `(code, deleted)`；SQL Server 的 UNIQUE 约束认为多个 NULL 彼此相等，那里改用
  `code IS NOT NULL` 的筛选唯一索引（同 `_SOURCE_ID_UNIQUE`）
- 回填**幂等**：只改 `code IS NULL` 的行（`backfill_material_codes`），
  重复 upgrade 不会覆盖已生成的编号，也不会重改用户手工设过的 `code`
- 加列步骤也幂等（`_has_column`）：开发环境的 lifespan 会对当前模型跑
  `create_all`，在「模型先落地、迁移后跑」的库里这两列可能已经在了
  （同 `d0000000usertz` 的「补齐历史遗留必须幂等」）

`downgrade` 删索引 + 删两列（回填的编号随列一起没，不单独回滚数据）。
"""

import sqlalchemy as sa

from alembic import op

import backend.common.model

from backend.plugin.materials.backfill import backfill_material_codes

# revision identifiers, used by Alembic.
revision = 'pm000002materialcode'
down_revision = 'pm000001seq'
branch_labels = None
depends_on = None

_TABLE = 'pm_material'
_UNIQUE_NAME = 'uk_pm_material_code_deleted'


def _columns() -> set[str]:
    """现有列名集合（用 inspector，五种方言变体都要能跑）"""
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(_TABLE)}


def _has_code_unique() -> bool:
    """`(code, deleted)` 的唯一索引/约束在不在（mssql 是筛选索引，其余是唯一约束）"""
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if bind.dialect.name == 'mssql':
        return any(i['name'] == _UNIQUE_NAME for i in insp.get_indexes(_TABLE))
    return any(c['name'] == _UNIQUE_NAME for c in insp.get_unique_constraints(_TABLE))


def _create_code_unique() -> None:
    bind = op.get_bind()
    if bind.dialect.name == 'mssql':
        op.create_index(
            _UNIQUE_NAME,
            _TABLE,
            ['code', 'deleted'],
            unique=True,
            mssql_where=sa.text('code IS NOT NULL'),
        )
    else:
        op.create_unique_constraint(_UNIQUE_NAME, _TABLE, ['code', 'deleted'])


def _drop_code_unique() -> None:
    bind = op.get_bind()
    if bind.dialect.name == 'mssql':
        op.drop_index(_UNIQUE_NAME, table_name=_TABLE)
    else:
        op.drop_constraint(_UNIQUE_NAME, _TABLE, type_='unique')


def upgrade() -> None:
    columns = _columns()

    if 'code' not in columns:
        op.add_column(
            _TABLE,
            sa.Column(
                'code',
                backend.common.model.UniversalStr(length=16),
                nullable=True,
                comment='材料编号（MAT-001）',
            ),
        )
    if 'price_source' not in columns:
        op.add_column(
            _TABLE,
            sa.Column(
                'price_source',
                backend.common.model.UniversalStr(length=16),
                nullable=True,
                comment='当前价格来源',
            ),
        )

    if not _has_code_unique():
        _create_code_unique()

    # 数据迁移：按 `source_id` 回填 MAT-001…MAT-100（幂等，只填 code 为空的行）
    backfill_material_codes(op.get_bind())


def downgrade() -> None:
    if _has_code_unique():
        _drop_code_unique()

    columns = _columns()
    if 'code' in columns:
        op.drop_column(_TABLE, 'code')
    if 'price_source' in columns:
        op.drop_column(_TABLE, 'price_source')
