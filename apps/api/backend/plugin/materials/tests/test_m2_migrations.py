"""M2 · 迁移 / 权限码守卫（T12）。

- **迁移 id 唯一 + 链对**：`pm000002materialcode` / `pm000003pricehistory` 的 revision id 不重复，
  且 `pm000003pricehistory → pm000002materialcode → pm000001seq` 的链接对（断了的话
  `upgrade head` 到不了新表 / 新列）
- **数据迁移幂等**：`backfill_material_codes` 只填 `code IS NULL` 的行 —— 重复执行不覆盖已生成的
  编号，也不重改用户手工设过的 `code`
- **权限码有种子菜单**：`pm:price:view` 在**三个方言**的 init 里都有带它的菜单
  （`test_permission_codes.py` 只要求「某个种子文件里出现过」，这里钉死「三个方言都要有」）
"""

import re

from pathlib import Path

from sqlalchemy import create_engine, text

from backend.core.path_conf import BASE_PATH
from backend.database.db import get_database_url
from backend.plugin.materials.backfill import backfill_material_codes

SQL_DIR = Path(__file__).resolve().parents[1] / 'sql'
DIALECTS = ('mysql', 'postgresql', 'sqlserver')


def _sync_engine():
    url = get_database_url(unittest=True).render_as_string(hide_password=False)
    sync_url = url.replace('+asyncpg', '+psycopg').replace('+aioodbc', '+pyodbc').replace('+asyncmy', '+pymysql')
    return create_engine(sync_url, future=True)


# ─── 迁移 id 唯一 + 链对 ───────────────────────────────────────────────────────────


def test_pm_m2_revision_ids_are_unique_and_chained() -> None:
    """两条 M2 revision 的 id 不重复，且 down_revision 链接对"""
    versions_dir = BASE_PATH / 'alembic' / 'versions'
    revisions: dict[str, str] = {}
    down: dict[str, str] = {}

    for path in versions_dir.glob('*.py'):
        body = path.read_text(encoding='utf-8')
        rev = re.search(r"^revision\s*=\s*['\"]([^'\"]+)['\"]", body, re.MULTILINE)
        if not rev:
            continue
        rid = rev.group(1)
        assert rid not in revisions, f'重复的 revision id：{rid}（{revisions[rid]} 与 {path.name}）'
        revisions[rid] = path.name
        dm = re.search(r"^down_revision\s*=\s*['\"]([^'\"]*)['\"]", body, re.MULTILINE)
        if dm:
            down[rid] = dm.group(1)

    assert 'pm000002materialcode' in revisions, '缺迁移 pm000002materialcode'
    assert 'pm000003pricehistory' in revisions, '缺迁移 pm000003pricehistory'
    assert down.get('pm000002materialcode') == 'pm000001seq', (
        f'pm000002materialcode 应接在 pm000001seq 后面，实际 down_revision={down.get("pm000002materialcode")!r}'
    )
    actual_down = down.get('pm000003pricehistory')
    assert actual_down == 'pm000002materialcode', (
        f'pm000003pricehistory 应接在 pm000002materialcode 后面，实际 down_revision={actual_down!r}'
    )


# ─── 数据迁移幂等 ───────────────────────────────────────────────────────────────


def test_material_code_backfill_is_idempotent() -> None:
    """`backfill_material_codes` 只填 code 为空的行：重复执行不覆盖已有编号

    四步：① 两行 source_id=1/2、code 为空 → 回填成 MAT-001/MAT-002；② 手工把 1 改成 KEEP、
    再回填一次 → 还是 KEEP（不覆盖）；③ 2 的编号保持不变；④ 收尾清掉测试行。
    """
    engine = _sync_engine()
    try:
        with engine.begin() as conn:
            conn.execute(text('DELETE FROM pm_material WHERE source_id IN (1, 2)'))
            conn.execute(
                text(
                    'INSERT INTO pm_material '
                    '(id, kind, category, name_cn, name_en, unit, currency, active, source_id, created_time, deleted) '
                    "VALUES (9000000000000101, 'PLC', 'BMS', '回填1', 'B1', '台', 'RMB', true, 1, now(), 0)"
                )
            )
            conn.execute(
                text(
                    'INSERT INTO pm_material '
                    '(id, kind, category, name_cn, name_en, unit, currency, active, source_id, created_time, deleted) '
                    "VALUES (9000000000000102, 'PLC', 'BMS', '回填2', 'B2', '台', 'RMB', true, 2, now(), 0)"
                )
            )

            # 第一次回填
            backfill_material_codes(conn)
            code1 = conn.execute(text('SELECT code FROM pm_material WHERE source_id = 1')).scalar()
            code2 = conn.execute(text('SELECT code FROM pm_material WHERE source_id = 2')).scalar()
            assert code1 == 'MAT-001', f'source_id=1 回填成 {code1!r}，应为 MAT-001'
            assert code2 == 'MAT-002', f'source_id=2 回填成 {code2!r}，应为 MAT-002'

            # 手工改掉 1 的编号，再回填一次 → 不覆盖（幂等）
            conn.execute(text("UPDATE pm_material SET code = 'KEEP' WHERE source_id = 1"))
            backfill_material_codes(conn)
            assert conn.execute(text('SELECT code FROM pm_material WHERE source_id = 1')).scalar() == 'KEEP', (
                '回填覆盖了用户手工设过的 code —— 幂等被破坏'
            )
            assert conn.execute(text('SELECT code FROM pm_material WHERE source_id = 2')).scalar() == 'MAT-002'

            conn.execute(text('DELETE FROM pm_material WHERE source_id IN (1, 2)'))
    finally:
        engine.dispose()


# ─── 权限码有种子菜单 ─────────────────────────────────────────────────────────────


def test_pm_price_view_perm_has_seed_menu_in_every_dialect() -> None:
    """`pm:price:view` 在三个方言的 init（雪花 + 自增两份）里都有带它的菜单

    少了的话非超管永远拿不到金额权限（`test_permission_codes.py` 只要求「某个种子文件出现过」，
    不够 —— 某个方言漏了，那个库上建的角色就永远看不到金额）。
    """
    missing = []
    for dialect in DIALECTS:
        for kind in ('init.sql', 'init_snowflake.sql'):
            path = SQL_DIR / dialect / kind
            body = path.read_text(encoding='utf-8')
            if "'pm:price:view'" not in body:
                missing.append(f'{dialect}/{kind}')
    assert not missing, f'这些种子文件没有带 pm:price:view 的菜单：{missing}'
