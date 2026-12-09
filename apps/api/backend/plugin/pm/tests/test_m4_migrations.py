"""M4 · 迁移 / 权限码 / 种子守卫。

- **迁移链**：`pm000005quote → pm000004si` 链接对，revision id 不重复
- **权限码有种子菜单**：5 个 `pm:quote:*` 码在三个方言的 init（雪花 + 自增）里都有带它的菜单
- **三张表建在迁移里、不在种子里**（同 M1 的 `pm_doc_seq`）
- **destroy 删三张表 + 自己的菜单**：卸载只删自己，不碰 WIR 的「项目管理」
"""

import re

from backend.core.path_conf import BASE_PATH

SQL_DIR = BASE_PATH / 'plugin' / 'pm' / 'sql'
DIALECTS = ('mysql', 'postgresql', 'sqlserver')

#: M4 新增的权限码 —— 每个都要有种子菜单带它（test_permission_codes 三方对账）
PM_M4_PERM_CODES = (
    'pm:quote:list',
    'pm:quote:add',
    'pm:quote:edit',
    'pm:quote:del',
    'pm:quote:export',
)

M4_TABLES = ('pm_quote', 'pm_quote_item', 'pm_work_item')


def test_pm_m4_revision_ids_are_unique_and_chained() -> None:
    """`pm000005quote` 接在 `pm000004si` 后面，且 revision id 全仓唯一"""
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

    assert 'pm000005quote' in revisions, '缺迁移 pm000005quote'
    assert down.get('pm000005quote') == 'pm000004si', (
        f'pm000005quote 应接在 pm000004si 后面，实际 down_revision={down.get("pm000005quote")!r}'
    )


def test_every_pm_m4_perm_code_has_seed_menu_in_every_dialect() -> None:
    """5 个 pm:quote:* 码在三个方言的 init（雪花 + 自增）里都有带它的菜单"""
    missing = []
    for dialect in DIALECTS:
        for kind in ('init.sql', 'init_snowflake.sql'):
            path = SQL_DIR / dialect / kind
            body = path.read_text(encoding='utf-8')
            missing.extend(f'{dialect}/{kind}:{code}' for code in PM_M4_PERM_CODES if f"'{code}'" not in body)
    assert not missing, f'这些权限码在种子文件里没有带它的菜单：{missing}'


def test_tables_are_not_created_in_seed_sql() -> None:
    """三张表归 alembic 迁移，种子 SQL 里不建表（避免第二份真相源）"""
    for dialect in DIALECTS:
        for kind in ('init.sql', 'init_snowflake.sql'):
            body = (SQL_DIR / dialect / kind).read_text(encoding='utf-8').lower()
            for table in M4_TABLES:
                assert f'create table {table}' not in body, f'{dialect}/{kind} 里建了 {table}，应归迁移'


def test_destroy_drops_the_three_tables_and_quote_menus() -> None:
    """卸载只删自己：destroy 删三张表 + 报价单菜单，不碰「项目管理」"""
    for dialect in DIALECTS:
        for kind in ('destroy.sql', 'destroy_snowflake.sql'):
            body = (SQL_DIR / dialect / kind).read_text(encoding='utf-8').lower()
            for table in M4_TABLES:
                assert f'drop table if exists {table}' in body, f'{dialect}/{kind} 没删 {table}'
            assert 'pluginpmquote' in body, f'{dialect}/{kind} 没删报价单页面菜单'
            assert '项目管理' not in body, f'{dialect}/{kind} 动了 WIR 的顶层「项目管理」目录'
