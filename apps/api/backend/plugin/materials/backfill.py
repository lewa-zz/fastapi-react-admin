"""材料编号回填（迁移 `pm000002materialcode` 与测试共用）。

只回填 `source_id` 1..100、`code` 为空、未删除的行，编号 = `MAT-{source_id:03d}`：
`source_id=1 → MAT-001`、`source_id=100 → MAT-100`（方案 §8 的排序规则按 `source_id`）。

幂等：只改 `code IS NULL` 的行 —— 重复执行不会覆盖已生成的编号，也不会重改
用户在界面上手工设过 `code` 的行。

刻意**不 import 模型**（用 `sa.table` 拼轻量表）：迁移要在「当时那个 schema」上执行，
而模型是「现在这个 schema」（`backend/utils/data_migration.py: _lightweight_table` 的口径）。
"""

import sqlalchemy as sa

from sqlalchemy.engine import Connection

#: 回填区间：源 Excel 的 `source_id` 是 1..100（方案 §2.1「历史 100 条」）
BACKFILL_SOURCE_ID_MIN = 1
BACKFILL_SOURCE_ID_MAX = 100


def _material_table() -> sa.TableClause:
    return sa.table(
        'pm_material',
        sa.column('id'),
        sa.column('source_id'),
        sa.column('code'),
        sa.column('deleted'),
    )


def backfill_material_codes(conn: Connection) -> int:
    """回填 `pm_material.code`，返回改动的行数。

    每行一条 UPDATE（最多 100 行）：比起方言各自的 `LPAD` 拼接，在 Python 里拼
    `MAT-{n:03d}` 对三种方言一致，且天然只在「code 为空」的行上动手 —— 幂等。
    """
    t = _material_table()
    rows = conn.execute(
        sa.select(t.c.id, t.c.source_id).where(
            t.c.source_id.between(BACKFILL_SOURCE_ID_MIN, BACKFILL_SOURCE_ID_MAX),
            t.c.code.is_(None),
            t.c.deleted == 0,
        )
    ).all()

    for row_id, source_id in rows:
        conn.execute(sa.update(t).where(t.c.id == row_id).values(code=f'MAT-{int(source_id):03d}'))

    return len(rows)
