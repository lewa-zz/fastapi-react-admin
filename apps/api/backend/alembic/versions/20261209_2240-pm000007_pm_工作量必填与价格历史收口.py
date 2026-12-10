"""M5.1 收口：工作量的 code 变必填 / dc·discipline 可空、价格历史支持工作量行、报出单 1:1 唯一

Revision ID: pm000007
Revises: pm000006work
Create Date: 2026-12-09 22:40:00

M5 交付后核出来的四条口径差异，本迁移收口其中三条结构性部分（第四条是配置页 UI，不涉及 schema）：

1. `pm_work_item`：`code` 改 **NOT NULL**、`dc` / `discipline` 改可空。
   - 🔴 改 NOT NULL 之前**必须先把已有 NULL 行回填**（`WK-001…`，按 id 升序、跳过已占用的号）。
     开发库现在是空的，但生产不会是空的 —— 不许假设表里没数据。
   - 🔴 SQL Server 上**改「被唯一约束的列」的可空性是两个方向不对称的**：`NULL → NOT NULL` 被索引挡住
     （`Msg 5074` + `Msg 4922`）。所以先删唯一约束 → 改列 → 重建。三种方言都走这条顺序，不做分支。
   - `code` 变非空后，那条普通唯一约束就够用了，不再需要 mssql 的 `WHERE code IS NOT NULL` 过滤索引
     （原先要过滤是因为可空唯一键在 SQL Server 上会把多个 NULL 当成相等）。
2. `pm_price_history`：`material_id` 改可空 + 新增 `work_item_id`（可空）。
   工作量行改价也要留痕，而它没有材料主数据。两列**必居其一**由 service 层保证（不建 DB CHECK：
   三方言语义与迁移写法的成本都不值），索引各一条 `(x, id)`。
3. `pm_quote`：新增 `source_quote_id`（仅报出单有值）+ 唯一约束 —— 一张报入单只能生成一张报出单。
   ⚠️ 可空列上的唯一约束在 SQL Server 下会把多个 NULL 当成相等（存量报入单全是 NULL，第二条就插不进去），
   所以 mssql 用 `WHERE source_quote_id IS NOT NULL` 的筛选唯一索引，另两种方言用普通唯一约束
   （写法同 `pm_material.source_id` / `pm_quote_item.material_id` 那两处）。

幂等：所有加列 / 加索引都先过 inspector（开发环境 lifespan 对当前模型跑过 `create_all`，可能已经在）。
`downgrade` 反向走：删索引 → 改列 → 重建。
"""

import sqlalchemy as sa

from alembic import op
from sqlalchemy.engine import Connection

from backend.common.enums import DataBaseType
from backend.core.conf import settings
from backend.utils.data_migration import seeded_pk_mode

# revision identifiers, used by Alembic.
revision = 'pm000007'
down_revision = 'pm000006work'
branch_labels = None
depends_on = None

WORK_TABLE = 'pm_work_item'
WORK_CODE_UNIQUE = 'uk_pm_work_item_code_deleted'

HISTORY_TABLE = 'pm_price_history'
HISTORY_WORK_INDEX = 'ix_pm_price_history_work_item_id_id'

QUOTE_TABLE = 'pm_quote'
QUOTE_SOURCE_INDEX = 'uk_pm_quote_source_quote_id_deleted'

_IS_MSSQL = DataBaseType.sqlserver == settings.DATABASE_TYPE

#: 加价率的两条参数配置行 —— 空值表示「未配置」。schema 改完还要把这两行补进**已存在的库**：
#: 种子 SQL 只在 `fba init` 时执行，升级上来的库不会重灌种子（见 `backend/alembic` 分册）。
#: ID 与种子 SQL 里那两行一致（自增库 46/47、雪花库 2224875016875409435/6），
#: 这样「升级上来的库」和「新建的库」收敛到同一个 ID，且**不调 `snowflake.generate()`** ——
#: 迁移是部署时一个独立容器，不该把 Redis 变成它的前置依赖。
_MARKUP_CONFIGS = [
    (
        46,
        2224875016875409435,
        '材料加价率',
        'PM_MARKUP_MATERIAL',
        'JSON，类别 → 百分比，如 {"BMS控制柜": "15"}；留空 = 未配置（报出价 = 报入价并在单据上标注）',
    ),
    (
        47,
        2224875016875409436,
        '工作量加价率',
        'PM_MARKUP_WORK',
        'JSON，专业 → 百分比，如 {"弱电": "30"}；留空 = 未配置（报出价 = 报入价并在单据上标注）',
    ),
]

#: 用 Core `table()` 而不是手写 SQL —— `key` 在 MySQL 是保留字（要反引号）、
#: SQL Server 要 `[key]`、PostgreSQL 裸写就行。让方言自己加引号，别写三套。
_SYS_CONFIG = sa.table(
    'sys_config',
    sa.column('id'),
    sa.column('name'),
    sa.column('type'),
    sa.column('key'),
    sa.column('value'),
    sa.column('is_frontend'),
    sa.column('remark'),
    sa.column('created_time'),
)


def _ensure_markup_configs(conn: Connection) -> None:
    """按业务键（`key`）判存在，缺哪条补哪条。幂等，不依赖方言的 upsert 语法。"""
    snowflake_ids = seeded_pk_mode()
    for auto_pk, snow_pk, name, key, remark in _MARKUP_CONFIGS:
        hit = conn.execute(sa.select(sa.func.count()).select_from(_SYS_CONFIG).where(_SYS_CONFIG.c.key == key)).scalar()
        if hit:
            continue
        conn.execute(
            _SYS_CONFIG.insert().values(
                id=snow_pk if snowflake_ids else auto_pk,
                name=name,
                type='PM',
                key=key,
                value='',
                is_frontend=False,
                remark=remark,
                created_time=sa.func.now(),
            )
        )


def _columns(table: str) -> set[str]:
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _has_unique(table: str, name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if any(u['name'] == name for u in inspector.get_unique_constraints(table)):
        return True
    return any(i['name'] == name for i in inspector.get_indexes(table))


def _backfill_work_codes(conn: Connection) -> None:
    """把 `code IS NULL` 的行按 id 升序补成 `WK-###`，跳过已占用的号。

    纯 Python 处理，不拼方言 SQL（`lpad` / `RIGHT(...)` / `LPAD` 三套写法不值得为一次回填分叉）。
    幂等：只碰 NULL 行，已有值一个不动。
    """
    rows = conn.execute(sa.text(f'SELECT id, code FROM {WORK_TABLE}')).all()
    used = {str(code).upper() for _, code in rows if code}
    taken = {int(c.split('-')[1]) for c in used if c.startswith('WK-') and c.split('-')[-1].isdigit()}
    free = [n for n in range(1, 10000) if n not in taken]
    cursor = 0
    for pk, code in rows:
        if code:
            continue
        number = free[cursor]
        cursor += 1
        conn.execute(
            sa.text(f'UPDATE {WORK_TABLE} SET code = :code WHERE id = :pk'),
            {'code': f'WK-{number:03d}', 'pk': pk},
        )


def upgrade() -> None:
    conn = op.get_bind()

    # ── 4) 加价率的两条参数配置（数据迁移：已存在的库不会重跑种子）─────────────
    _ensure_markup_configs(conn)

    # ── 1) pm_work_item ──────────────────────────────────────────────────────
    if 'code' in _columns(WORK_TABLE):
        _backfill_work_codes(conn)

        # 先拆唯一约束，SQL Server 才允许把这一列改成 NOT NULL
        if _has_unique(WORK_TABLE, WORK_CODE_UNIQUE):
            op.drop_constraint(WORK_CODE_UNIQUE, WORK_TABLE, type_='unique')

        op.alter_column(
            WORK_TABLE, 'code', existing_type=sa.String(16), nullable=False, comment='工作量项编号（WK-001）'
        )
        op.alter_column(
            WORK_TABLE,
            'dc',
            existing_type=sa.String(8),
            nullable=True,
            comment='数据中心代号（DC1–DC5）',
        )
        op.alter_column(
            WORK_TABLE,
            'discipline',
            existing_type=sa.String(64),
            nullable=True,
            comment='专业（电气 / 给排水 / 弱电…）',
        )
        op.create_unique_constraint(WORK_CODE_UNIQUE, WORK_TABLE, ['code', 'deleted'])

    # ── 2) pm_price_history ─────────────────────────────────────────────────
    history_columns = _columns(HISTORY_TABLE)
    if 'material_id' in history_columns:
        op.alter_column(HISTORY_TABLE, 'material_id', existing_type=sa.BigInteger(), nullable=True)
    if 'work_item_id' not in history_columns:
        op.add_column(HISTORY_TABLE, sa.Column('work_item_id', sa.BigInteger(), nullable=True, comment='工作量项 ID'))
    if not _has_unique(HISTORY_TABLE, HISTORY_WORK_INDEX):
        op.create_index(HISTORY_WORK_INDEX, HISTORY_TABLE, ['work_item_id', 'id'])

    # ── 3) pm_quote ─────────────────────────────────────────────────────────
    if 'source_quote_id' not in _columns(QUOTE_TABLE):
        op.add_column(
            QUOTE_TABLE,
            sa.Column('source_quote_id', sa.BigInteger(), nullable=True, comment='来源报入单 ID'),
        )
    if not _has_unique(QUOTE_TABLE, QUOTE_SOURCE_INDEX):
        if _IS_MSSQL:
            # 多个 NULL 在 SQL Server 上彼此相等 —— 必须过滤，否则存量报入单（全 NULL）第二条就撞
            op.create_index(
                QUOTE_SOURCE_INDEX,
                QUOTE_TABLE,
                ['source_quote_id', 'deleted'],
                unique=True,
                mssql_where=sa.text('source_quote_id IS NOT NULL'),
            )
        else:
            op.create_unique_constraint(QUOTE_SOURCE_INDEX, QUOTE_TABLE, ['source_quote_id', 'deleted'])


def downgrade() -> None:
    # ── 3) pm_quote ─────────────────────────────────────────────────────────
    if _has_unique(QUOTE_TABLE, QUOTE_SOURCE_INDEX):
        if _IS_MSSQL:
            op.drop_index(QUOTE_SOURCE_INDEX, table_name=QUOTE_TABLE)
        else:
            op.drop_constraint(QUOTE_SOURCE_INDEX, QUOTE_TABLE, type_='unique')
    if 'source_quote_id' in _columns(QUOTE_TABLE):
        op.drop_column(QUOTE_TABLE, 'source_quote_id')

    # ── 2) pm_price_history ─────────────────────────────────────────────────
    if _has_unique(HISTORY_TABLE, HISTORY_WORK_INDEX):
        op.drop_index(HISTORY_WORK_INDEX, table_name=HISTORY_TABLE)
    if 'work_item_id' in _columns(HISTORY_TABLE):
        op.drop_column(HISTORY_TABLE, 'work_item_id')
    # ⚠️ 不回改 `material_id` 为 NOT NULL：存量的工作量行历史会是 NULL，硬改会失败。
    # 列宽松是可回滚的，数据丢失不是 —— 回滚到底线后 `material_id` 仍可空，模型侧也允许。

    # ── 1) pm_work_item ─────────────────────────────────────────────────────
    if 'code' in _columns(WORK_TABLE):
        if _has_unique(WORK_TABLE, WORK_CODE_UNIQUE):
            op.drop_constraint(WORK_CODE_UNIQUE, WORK_TABLE, type_='unique')
        op.alter_column(WORK_TABLE, 'dc', existing_type=sa.String(8), nullable=False, comment='数据中心代号（DC1–DC5）')
        op.alter_column(
            WORK_TABLE,
            'discipline',
            existing_type=sa.String(64),
            nullable=False,
            comment='专业（电气 / 给排水 / 弱电…）',
        )
        op.alter_column(
            WORK_TABLE, 'code', existing_type=sa.String(16), nullable=True, comment='工作量项编号（WK-001）'
        )
        op.create_unique_constraint(WORK_CODE_UNIQUE, WORK_TABLE, ['code', 'deleted'])
