"""pm 插件的种子 / 卸载 SQL：12 份文件齐全、30 行序列 + 2 条菜单。

盯的是几件「少一行 / 少一份 / 少一条菜单都照样跑」的事：

- **某个方言缺一份脚本。** `plugin/sql.py: get_plugin_sql()` 找不到文件就返回 `None`
  —— `fba init` / `fba add pm` 不报错，只是那个库上**一条序列都没有**，症状是 M3
  的单据一编号就现建行、历史号从 001 重发。
- **三个方言的 30 行不一致。** 少一行 = 那个库上少一条序列；`next_val` 写错 = 重发
  历史号。两种都不报错。
- **菜单没挂 / 挂错。** 少一条菜单 = `test_permission_codes` 报「权限码后端挂了守卫
  但种子菜单没带它」；把「项目管理」目录插进种子 = 那条 WIR 建的共用目录被误插 / 误删。

⚠️ 表 `pm_doc_seq` **不在这些脚本里建**：它归 alembic 迁移（`pm000001seq`）。
手写建表 DDL 进这里等于第二份真相源，会跟迁移静默分叉（同 `plugin/materials`
的 `test_pm_sql_scripts.py` 那条结论）。

⚠️ 断言只碰**形状**（文件名 / 行数 / 业务键 / ID 区间 / 菜单名 / 权限码），不比对整份
SQL 文本：正文措辞会改，钉死它只会让下一个人改注释也要来改测试。
"""

from __future__ import annotations

import re

from pathlib import Path

import pytest

SQL_DIR = Path(__file__).resolve().parents[1] / 'sql'

DIALECTS = ('mysql', 'postgresql', 'sqlserver')
SCRIPT_KINDS = ('init.sql', 'init_snowflake.sql', 'destroy.sql', 'destroy_snowflake.sql')

PACKS = ('MAIN', 'FITOUT')
KINDS = ('AUT', 'QIN', 'QTN')
SEEDED_DCS = ('DC1', 'DC2', 'DC3', 'DC4', 'DC5')

#: 卡片给的历史 AUT 号最大值 —— 种子 `next_val` 必须等于它 + 1
HISTORICAL_AUT_MAX = {
    ('DC1', 'MAIN'): 3,
    ('DC1', 'FITOUT'): 6,
    ('DC2', 'MAIN'): 8,
    ('DC2', 'FITOUT'): 0,
    ('DC3', 'MAIN'): 2,
    ('DC3', 'FITOUT'): 1,
    ('DC4', 'MAIN'): 2,
    ('DC4', 'FITOUT'): 0,
    ('DC5', 'MAIN'): 0,
    ('DC5', 'FITOUT'): 0,
}

#: 序列种子行的 ID 段：`2049629108299000901`–`0930`（避开 WIR 的 1xx、材料的 2xx、
#: 工单的 3xx，以及菜单的 7xx）
SEQ_ID_FLOOR = 2049629108299000901
ROW_COUNT = len(SEEDED_DCS) * len(PACKS) * len(KINDS)

#: 菜单 ID 段（7xx）：页面「单据编号」+ 按钮「查询」
MENU_ID_FLOOR = 2049629108299000701
PAGE_MENU = 'PluginPmDocSeq'
BUTTON_MENU = 'QueryPmDocSeq'
PERM_CODE = 'pm:docseq:list'

#: 一行序列的形状：`… 'BKK03', 'DC1', 'MAIN', 'AUT', 'BKK03-DC1-DRT-AUT', 4, …`
_ROW_RE = re.compile(r"'BKK03',\s*'(\w+)',\s*'(\w+)',\s*'(\w+)',\s*'([\w-]+)',\s*(\d+)")


def _read(dialect: str, kind: str) -> str:
    path = SQL_DIR / dialect / kind
    assert path.is_file(), f'缺脚本：{path.relative_to(SQL_DIR.parent.parent)}'
    body = path.read_text(encoding='utf-8')
    assert body.strip(), f'脚本是空的：{path}'
    return body


def _rows(body: str) -> dict[tuple[str, str, str], tuple[str, int]]:
    """解析出 `(dc, pack, kind) -> (prefix, next_val)` 的表"""
    rows: dict[tuple[str, str, str], tuple[str, int]] = {}
    for match in _ROW_RE.finditer(body):
        dc, pack, kind, prefix, next_val = match.groups()
        key = (dc, pack, kind)
        assert key not in rows, f'重复的序列行：{key}（唯一键是 (project, dc, pack, doc_type)，插两次会撞约束）'
        rows[key] = (prefix, int(next_val))
    return rows


@pytest.mark.parametrize('dialect', DIALECTS)
def test_every_dialect_has_all_four_scripts(dialect: str) -> None:
    """缺一份的表现是「那个库上静默没有序列」，不是报错 —— 所以按名字逐个点名"""
    missing = [kind for kind in SCRIPT_KINDS if not (SQL_DIR / dialect / kind).is_file()]
    assert not missing, f'{dialect} 缺这些脚本：{missing}（`get_plugin_sql` 找不到就返回 None，安装照样成功）'

    assert len(list((SQL_DIR / dialect).iterdir())) == len(SCRIPT_KINDS), (
        f'{dialect} 目录里多出别的文件，检查是不是把方言写错层了：'
        f'{sorted(p.name for p in (SQL_DIR / dialect).iterdir())}'
    )


@pytest.mark.parametrize('kind', ('init.sql', 'init_snowflake.sql'))
@pytest.mark.parametrize('dialect', DIALECTS)
def test_every_dialect_seeds_the_same_thirty_rows(dialect: str, kind: str) -> None:
    """三个方言语义必须一致 —— 少一行就是那条序列在某个库上不存在"""
    rows = _rows(_read(dialect, kind))

    expected_keys = {(dc, pack, doc_kind) for dc in SEEDED_DCS for pack in PACKS for doc_kind in KINDS}
    assert set(rows) == expected_keys, f'{dialect}/{kind} 的序列集合不对：缺 {sorted(expected_keys - set(rows))}'
    assert len(rows) == ROW_COUNT, f'{dialect}/{kind} 应为 {ROW_COUNT} 行，实际 {len(rows)}'


@pytest.mark.parametrize('kind', ('init.sql', 'init_snowflake.sql'))
@pytest.mark.parametrize('dialect', DIALECTS)
def test_next_val_matches_the_historical_matrix(dialect: str, kind: str) -> None:
    """AUT 接着历史号发（max+1），QIN/QTN 无历史从 001 起"""
    rows = _rows(_read(dialect, kind))

    for (dc, pack), history_max in HISTORICAL_AUT_MAX.items():
        assert rows[dc, pack, 'AUT'][1] == history_max + 1, (
            f'{dialect}/{kind} 的 {dc}/{pack}/AUT next_val={rows[dc, pack, "AUT"][1]}，应为 {history_max + 1}'
        )

    for dc in SEEDED_DCS:
        for pack in PACKS:
            for doc_kind in ('QIN', 'QTN'):
                assert rows[dc, pack, doc_kind][1] == 1, f'{dialect}/{kind} 的 {dc}/{pack}/{doc_kind} 不是从 1 起'


@pytest.mark.parametrize('kind', ('init.sql', 'init_snowflake.sql'))
@pytest.mark.parametrize('dialect', DIALECTS)
def test_prefix_column_follows_the_number_format(dialect: str, kind: str) -> None:
    """主楼不带 `MAIN` 段，FITOUT 带 `FITOUT` 段 —— 拼错就是所有编号格式全错"""
    rows = _rows(_read(dialect, kind))

    assert rows['DC1', 'MAIN', 'AUT'][0] == 'BKK03-DC1-DRT-AUT'
    assert rows['DC1', 'FITOUT', 'AUT'][0] == 'BKK03-DC1-FITOUT-DRT-AUT'
    for (dc, pack, doc_kind), (prefix, _) in rows.items():
        assert ('FITOUT' in prefix) is (pack == 'FITOUT'), f'{dc}/{pack}/{doc_kind} 的 prefix={prefix} 和标段对不上'
        assert 'MAIN' not in prefix, f'{dc}/{pack}/{doc_kind} 的 prefix 里出现了 MAIN 段：{prefix}'


@pytest.mark.parametrize('dialect', DIALECTS)
def test_snowflake_init_uses_fixed_ids_in_the_pm_range(dialect: str) -> None:
    """雪花模式的三份用同一套固定 ID（跨环境可复现）：序列 9xx 段、菜单 7xx 段"""
    body = _read(dialect, 'init_snowflake.sql')
    seq_ids = {int(value) for value in re.findall(r'\b(20496291082990009\d{2})\b', body)}
    menu_ids = {int(value) for value in re.findall(r'\b(20496291082990007\d{2})\b', body)}

    assert seq_ids == {SEQ_ID_FLOOR + offset for offset in range(ROW_COUNT)}, (
        f'{dialect} 的序列固定 ID 集合不对：{sorted(seq_ids)}'
    )
    # M1 只有 701/702（单据编号页）；M3 在 7xx 段又加了往来单位（703–707）
    # 与邮件日志（708–710）
    assert menu_ids == {MENU_ID_FLOOR + offset for offset in range(10)}, (
        f'{dialect} 的菜单固定 ID 集合不对：{sorted(menu_ids)}'
    )


@pytest.mark.parametrize('dialect', DIALECTS)
def test_non_snowflake_init_does_not_depend_on_generated_ids(dialect: str) -> None:
    """自增主键模式的那三份不写死任何雪花 ID（ID 由数据库自增）"""
    body = _read(dialect, 'init.sql')
    hardcoded = re.findall(r'\b(2049629108299\d{6})\b', body)
    assert not hardcoded, f'{dialect}/init.sql 里写死了雪花 ID：{hardcoded}（自增主键模式下这些 ID 没有意义）'


@pytest.mark.parametrize('kind', ('init.sql', 'init_snowflake.sql'))
@pytest.mark.parametrize('dialect', DIALECTS)
def test_init_writes_pm_menu_and_permission_code(dialect: str, kind: str) -> None:
    """init 挂上自己的两条菜单，且权限码 `pm:docseq:list` 落在按钮菜单上

    少了权限码 = `test_permission_codes` 报「后端挂了守卫、种子菜单没带它」→ 非超管永远 403。
    """
    body = _read(dialect, kind)
    assert PAGE_MENU in body, f'{dialect}/{kind} 没有页面菜单 {PAGE_MENU}'
    assert BUTTON_MENU in body, f'{dialect}/{kind} 没有按钮菜单 {BUTTON_MENU}'
    assert PERM_CODE in body, f'{dialect}/{kind} 没有权限码 {PERM_CODE}，非超管会被永久 403'


@pytest.mark.parametrize('kind', ('init.sql', 'init_snowflake.sql'))
@pytest.mark.parametrize('dialect', DIALECTS)
def test_init_never_creates_the_project_directory(dialect: str, kind: str) -> None:
    """顶层「项目管理」是 WIR 建的、共用 —— pm 只挂子菜单，不 INSERT 它

    标题「项目管理」是那条目录的显示名：它出现在 init 里说明 pm 把父目录也插了一遍，
    要么撞唯一键、要么在 WIR 没装的库上凭空造出一条别人家的目录。
    """
    body = _read(dialect, kind)
    assert '项目管理' not in body, f'{dialect}/{kind} 插入了顶层「项目管理」目录，那是 WIR 建的和它共用的'


@pytest.mark.parametrize('kind', ('destroy.sql', 'destroy_snowflake.sql'))
@pytest.mark.parametrize('dialect', DIALECTS)
def test_destroy_deletes_pm_menu_and_drops_table(dialect: str, kind: str) -> None:
    """卸载只删自己：删两条菜单 + 删表，不碰 WIR 的「项目管理」"""
    body = _read(dialect, kind)

    assert re.search(r'drop\s+table\s+if\s+exists\s+pm_doc_seq', body, re.IGNORECASE), (
        f'{dialect}/{kind} 没有 `DROP TABLE IF EXISTS pm_doc_seq`'
    )
    assert PAGE_MENU in body, f'{dialect}/{kind} 没有删除页面菜单 {PAGE_MENU}'
    assert BUTTON_MENU in body, f'{dialect}/{kind} 没有删除按钮菜单 {BUTTON_MENU}'
    assert '项目管理' not in body, f'{dialect}/{kind} 动了 WIR 的顶层「项目管理」目录'


@pytest.mark.parametrize('dialect', DIALECTS)
def test_init_uses_the_dialect_own_now_function(dialect: str) -> None:
    """时间列用各方言自己的函数：sqlserver 没有 `now()`，mysql/pg 没有 `GETDATE()`"""
    body = _read(dialect, 'init_snowflake.sql')
    if dialect == 'sqlserver':
        assert 'GETDATE()' in body, 'sqlserver 的种子没用 GETDATE()'
        assert 'now()' not in body.lower(), 'sqlserver 的种子里出现了 now()'
    else:
        assert 'now()' in body.lower(), f'{dialect} 的种子没用 now()'
        assert 'getdate' not in body.lower(), f'{dialect} 的种子里出现了 GETDATE()'
