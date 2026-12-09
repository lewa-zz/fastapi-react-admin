"""M3 · 迁移 / 权限码 / 种子守卫。

- **迁移链**：`pm000004si → pm000003pricehistory` 链接对，revision id 不重复
- **权限码有种子菜单**：11 个 `pm:*` 码（SI ×5 / party ×4 / mail ×2）在三个方言的
  init（雪花 + 自增）里都有带它的菜单（`test_permission_codes.py` 只要求「某个种子文件出现过」，
  这里钉死「三个方言都要有」）
- **四张表建在迁移里、不在种子里**（同 M1 的 `pm_doc_seq`：表归 alembic，种子只灌数据 / 菜单）
- **destroy 删四张表**：卸载只删自己，不碰 WIR 的「项目管理」
"""

import re

from backend.core.path_conf import BASE_PATH

SQL_DIR = BASE_PATH / 'plugin' / 'pm' / 'sql'
DIALECTS = ('mysql', 'postgresql', 'sqlserver')

#: M3 新增的权限码 —— 每个都要有种子菜单带它（test_permission_codes 三方对账）
PM_M3_PERM_CODES = (
    'pm:si:list',
    'pm:si:add',
    'pm:si:edit',
    'pm:si:del',
    'pm:si:send',
    'pm:party:list',
    'pm:party:add',
    'pm:party:edit',
    'pm:party:del',
    'pm:mail:list',
    'pm:mail:test',
)

M3_TABLES = ('pm_si', 'pm_si_file', 'pm_party', 'pm_mail_log')


def test_pm_m3_revision_ids_are_unique_and_chained() -> None:
    """`pm000004si` 接在 `pm000003pricehistory` 后面，且 revision id 全仓唯一"""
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

    assert 'pm000004si' in revisions, '缺迁移 pm000004si'
    assert down.get('pm000004si') == 'pm000003pricehistory', (
        f'pm000004si 应接在 pm000003pricehistory 后面，实际 down_revision={down.get("pm000004si")!r}'
    )


def test_every_pm_m3_perm_code_has_seed_menu_in_every_dialect() -> None:
    """11 个 pm 权限码在三个方言的 init（雪花 + 自增）里都有带它的菜单"""
    missing = []
    for dialect in DIALECTS:
        for kind in ('init.sql', 'init_snowflake.sql'):
            path = SQL_DIR / dialect / kind
            body = path.read_text(encoding='utf-8')
            missing.extend(f'{dialect}/{kind}:{code}' for code in PM_M3_PERM_CODES if f"'{code}'" not in body)
    assert not missing, f'这些权限码在种子文件里没有带它的菜单：{missing}'


def test_tables_are_not_created_in_seed_sql() -> None:
    """四张表归 alembic 迁移，种子 SQL 里不建表（避免第二份真相源，同 pm_doc_seq）"""
    for dialect in DIALECTS:
        for kind in ('init.sql', 'init_snowflake.sql'):
            body = (SQL_DIR / dialect / kind).read_text(encoding='utf-8').lower()
            for table in M3_TABLES:
                assert f'create table {table}' not in body, f'{dialect}/{kind} 里建了 {table}，应归迁移'


def test_destroy_drops_the_four_tables_and_menus() -> None:
    """卸载只删自己：destroy 删四张表 + 自己的菜单，不碰「项目管理」"""
    for dialect in DIALECTS:
        for kind in ('destroy.sql', 'destroy_snowflake.sql'):
            body = (SQL_DIR / dialect / kind).read_text(encoding='utf-8').lower()
            for table in M3_TABLES:
                assert f'drop table if exists {table}' in body, f'{dialect}/{kind} 没删 {table}'
            assert 'pluginpmsi' in body, f'{dialect}/{kind} 没删 SI 页面菜单'
            assert 'pluginpmparty' in body, f'{dialect}/{kind} 没删往来单位页面菜单'
            assert 'pluginpmmail' in body, f'{dialect}/{kind} 没删邮件日志页面菜单'
            assert '项目管理' not in body, f'{dialect}/{kind} 动了 WIR 的顶层「项目管理」目录'


def test_init_never_creates_the_project_directory() -> None:
    """顶层「项目管理」是 WIR 建的、共用 —— pm 只挂子菜单，不 INSERT 它"""
    for dialect in DIALECTS:
        for kind in ('init.sql', 'init_snowflake.sql'):
            body = (SQL_DIR / dialect / kind).read_text(encoding='utf-8')
            assert '项目管理' not in body, f'{dialect}/{kind} 插入了顶层「项目管理」目录'
