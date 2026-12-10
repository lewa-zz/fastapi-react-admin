"""报价单详情 / 列表的冗余字段（si_no / si_title / party_name）+ 报价单附件（上传 / 列表 / 下载）。

- **路径是 `/api/v1/sys/pm/quote*`**（扩展级插件，prefix="/pm" 挂在 /sys 下）。
- 详情冗余：`GetPmQuoteDetail` 带 `si_no` / `si_title`（`si_id → pm_si.si_no / title`）与
  `party_name`（`party_id → pm_party.name`），走 `get_quote_detail` 的显式 select。
- 列表冗余：同一份 DTO 走分页，`get_quote_list` 按**当前页**的 `si_id` 集合整页补一次
  `pm_si`（不 N+1、不动 select / 排序白名单）；软删的 SI（`deleted != 0`）不聚合。
- 附件走 `file_service.upload`（存储：本地 / 对象），`pm_quote_file` 记 `file_id` + 快照名；
  下载走 `GET /sys/files/{pk}/download`（带 JWT）。
"""

from __future__ import annotations

import asyncio

from typing import TYPE_CHECKING

import pytest

from sqlalchemy import text

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url

if TYPE_CHECKING:
    from collections.abc import Iterator

    from starlette.testclient import TestClient

PM_QUOTE = '/sys/pm/quote'
PM_SI = '/sys/pm/si'
PM_PARTY = '/sys/pm/parties'

#: 独立的假 DC，避开其它测试的 DC 与种子的 DC1–DC5
TEST_DC = 'DCQF'


def purge() -> None:
    """硬删报价 / SI / 往来单位 + 假 DC 的序列行（接口删除是逻辑删除，唯一约束还占着）。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await db.execute(text('DELETE FROM pm_quote_file'))
                await db.execute(text('DELETE FROM pm_quote_item'))
                await db.execute(text('DELETE FROM pm_quote'))
                await db.execute(text('DELETE FROM pm_si_file'))
                await db.execute(text('DELETE FROM pm_si'))
                await db.execute(text('DELETE FROM pm_party'))
                await db.execute(text(f"DELETE FROM pm_doc_seq WHERE dc = '{TEST_DC}'"))
        finally:
            await engine.dispose()

    asyncio.run(_run())


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    purge()
    yield
    purge()


def create_si(client: TestClient, headers: dict[str, str], **overrides: object) -> dict:
    payload = {'dc': TEST_DC, 'pack': 'MAIN', 'title': '测试指令单', **overrides}
    res = client.post(PM_SI, headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()['data']


def create_party(client: TestClient, headers: dict[str, str], **overrides: object) -> dict:
    payload = {'name': '测试分包', 'role': 'SUBCON', **overrides}
    res = client.post(PM_PARTY, headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()['data']


def create_quote(client: TestClient, headers: dict[str, str], **overrides: object) -> dict:
    payload = {'direction': 'IN', 'dc': TEST_DC, 'pack': 'MAIN', **overrides}
    res = client.post(PM_QUOTE, headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()['data']


def list_quotes(client: TestClient, headers: dict[str, str], **params: str | int) -> dict:
    """调列表接口（限定本用例的假 DC），返回分页 data。"""
    res = client.get(PM_QUOTE, headers=headers, params={'dc': TEST_DC, 'size': 100, **params})
    assert res.status_code == 200, res.text
    return res.json()['data']


def row_of(data: dict, quote_id: int) -> dict:
    """在分页 items 里按 id 取本用例那一行。"""
    return next(item for item in data['items'] if item['id'] == quote_id)


def test_quote_detail_returns_si_no_and_party_name(client: TestClient, token_headers: dict[str, str]) -> None:
    """详情冗余：`si_id` → `si_no`、`party_id` → `party_name`。"""
    si = create_si(client, token_headers)
    party = create_party(client, token_headers)
    quote = create_quote(client, token_headers, si_id=si['id'], party_id=party['id'])

    res = client.get(f'{PM_QUOTE}/{quote["id"]}', headers=token_headers)
    assert res.status_code == 200, res.text
    data = res.json()['data']
    assert data['si_no'] == si['si_no']
    assert data['si_title'] == si['title']
    assert data['party_name'] == party['name']


def test_quote_detail_si_title_none_without_si(client: TestClient, token_headers: dict[str, str]) -> None:
    """未关联 SI 时，详情返回的 `si_title` 为 None。"""
    quote = create_quote(client, token_headers)

    res = client.get(f'{PM_QUOTE}/{quote["id"]}', headers=token_headers)
    assert res.status_code == 200, res.text
    data = res.json()['data']
    assert data['si_title'] is None


def test_quote_list_returns_si_no_and_title(client: TestClient, token_headers: dict[str, str]) -> None:
    """列表整页聚合：关联了 SI 的行 `si_no` / `si_title` 都非空，未关联的行仍为 None。"""
    si = create_si(client, token_headers)
    linked = create_quote(client, token_headers, si_id=si['id'])
    unlinked = create_quote(client, token_headers)

    data = list_quotes(client, token_headers, direction='IN')
    # 分页计数不受影响（补聚合不 join，`total` 仍是行数）
    assert data['total'] == 2

    linked_row = row_of(data, linked['id'])
    assert linked_row['si_no'] == si['si_no']
    assert linked_row['si_title'] == si['title']

    unlinked_row = row_of(data, unlinked['id'])
    assert unlinked_row['si_no'] is None
    assert unlinked_row['si_title'] is None


def test_quote_list_out_direction_returns_si_no_and_title(client: TestClient, token_headers: dict[str, str]) -> None:
    """报出单（direction=OUT）的列表也要聚合 `si_no` / `si_title`。"""
    si = create_si(client, token_headers)
    quote = create_quote(client, token_headers, direction='OUT', si_id=si['id'])

    data = list_quotes(client, token_headers, direction='OUT')
    row = row_of(data, quote['id'])
    assert row['si_no'] == si['si_no']
    assert row['si_title'] == si['title']


def test_quote_list_skips_deleted_si(client: TestClient, token_headers: dict[str, str]) -> None:
    """软删的 SI（`deleted != 0`）不聚合：口径同详情，视同没关联。"""
    si = create_si(client, token_headers)
    quote = create_quote(client, token_headers, si_id=si['id'])

    res = client.request('DELETE', PM_SI, headers=token_headers, json={'pks': [si['id']]})
    assert res.status_code == 200, res.text

    row = row_of(list_quotes(client, token_headers, direction='IN'), quote['id'])
    # 外键值还在（报价单没动），但聚不出编号 / 标题
    assert row['si_id'] == si['id']
    assert row['si_no'] is None
    assert row['si_title'] is None


def test_upload_list_and_download_quote_file(client: TestClient, token_headers: dict[str, str]) -> None:
    """上传附件（kind 默认 ATTACH）→ 列表回显 → 按 file_id 下载取回原始内容。"""
    quote = create_quote(client, token_headers)

    upload = client.post(
        f'{PM_QUOTE}/{quote["id"]}/files',
        headers=token_headers,
        files={'file': ('报价附件.pdf', b'%PDF-1.4 test quote attachment', 'application/pdf')},
    )
    assert upload.status_code == 200, upload.text
    file_data = upload.json()['data']
    assert file_data['kind'] == 'ATTACH'
    assert file_data['name'] == '报价附件.pdf'
    assert file_data['quote_id'] == quote['id']

    listing = client.get(f'{PM_QUOTE}/{quote["id"]}/files', headers=token_headers)
    assert listing.status_code == 200, listing.text
    rows = listing.json()['data']
    assert len(rows) == 1
    assert rows[0]['file_id'] == file_data['file_id']

    download = client.get(f'/sys/files/{file_data["file_id"]}/download', headers=token_headers)
    assert download.status_code == 200, download.text
    assert download.content == b'%PDF-1.4 test quote attachment'
