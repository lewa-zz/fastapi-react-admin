"""M5 · 迁移 / 权限码 / 种子守卫。

- **迁移链**：`pm000006work → pm000005quote` 链接对，revision id 不重复
- **权限码有种子菜单**：4 个 `pm:work:*` 码在三个方言的 init（雪花 + 自增）里都有带它的菜单
- **markup_rate 列归迁移**、不在种子里建表（同 M1/M4）
- **destroy 删自己的菜单**：006xx + 报出报价页，不碰 WIR 的「项目管理」
"""

import re

from backend.core.path_conf import BASE_PATH

SQL_DIR = BASE_PATH / 'plugin' / 'pm' / 'sql'
DIALECTS = ('mysql', 'postgresql', 'sqlserver')

#: M5 新增的权限码 —— 每个都要有种子菜单带它（test_permission_codes 三方对账）
PM_M5_PERM_CODES = (
    'pm:work:list',
    'pm:work:add',
    'pm:work:edit',
    'pm:work:del',
)

M5_MENU_NAMES = ('PluginPmWork', 'QueryPmWork', 'AddPmWork', 'EditPmWork', 'DeletePmWork', 'PluginPmQuoteOut')


def test_pm_m5_revision_ids_are_unique_and_chained() -> None:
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

    assert 'pm000006work' in revisions, '缺迁移 pm000006work'
    assert down.get('pm000006work') == 'pm000005quote', (
        f'pm000006work 应接在 pm000005quote 后面，实际 down_revision={down.get("pm000006work")!r}'
    )


def test_every_pm_m5_perm_code_has_seed_menu_in_every_dialect() -> None:
    missing = []
    for dialect in DIALECTS:
        for kind in ('init.sql', 'init_snowflake.sql'):
            path = SQL_DIR / dialect / kind
            body = path.read_text(encoding='utf-8')
            missing.extend(f'{dialect}/{kind}:{code}' for code in PM_M5_PERM_CODES if f"'{code}'" not in body)
    assert not missing, f'这些权限码在种子文件里没有带它的菜单：{missing}'


def test_destroy_drops_m5_menus_in_every_dialect() -> None:
    """卸载只删自己：destroy 删 006xx + 报出报价菜单，不碰「项目管理」。"""
    for dialect in DIALECTS:
        for kind in ('destroy.sql', 'destroy_snowflake.sql'):
            body = (SQL_DIR / dialect / kind).read_text(encoding='utf-8').lower()
            for name in M5_MENU_NAMES:
                assert name.lower() in body, f'{dialect}/{kind} 没删菜单 {name}'
            assert '项目管理' not in body, f'{dialect}/{kind} 动了 WIR 的顶层「项目管理」目录'
