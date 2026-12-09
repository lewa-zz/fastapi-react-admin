"""M5 · 工作量主数据（pm_work_item）CRUD + code 不可改。

- 路径 `/api/v1/sys/pm/work-items`（扩展级插件，prefix="/pm" 挂在 /sys 下）。
- code（WK-001）唯一、创建后不可改：Update DTO 没有该字段（同 `dept.code`）。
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

PM_WORK = '/sys/pm/work-items'

#: 独立的假 DC，避开种子的 DC1–DC5
TEST_DC = 'DCW'


def purge() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                await db.execute(text('DELETE FROM pm_quote_item'))
                await db.execute(text('DELETE FROM pm_quote'))
                await db.execute(text('DELETE FROM pm_work_item'))
        finally:
            await engine.dispose()

    asyncio.run(_run())


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    purge()
    yield
    purge()


def create_work_item(client: TestClient, headers: dict[str, str], **overrides: object) -> dict:
    payload = {'dc': TEST_DC, 'discipline': '电气', 'name_cn': '摄像机拆改', 'code': 'WK-901', **overrides}
    res = client.post(PM_WORK, headers=headers, json=payload)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body['code'] == 200, body
    return body['data']


def test_create_and_detail(client: TestClient, token_headers: dict[str, str]) -> None:
    data = create_work_item(client, token_headers)
    assert data['code'] == 'WK-901'
    assert data['name_cn'] == '摄像机拆改'
    assert data['discipline'] == '电气'
    assert isinstance(data['id'], str)  # 雪花 ID 字符串

    detail = client.get(f'{PM_WORK}/{data["id"]}', headers=token_headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()['data']['code'] == 'WK-901'


def test_list_and_filter(client: TestClient, token_headers: dict[str, str]) -> None:
    created = create_work_item(client, token_headers)
    page = client.get(PM_WORK, headers=token_headers).json()['data']
    assert page['total'] == 1
    assert page['items'][0]['id'] == created['id']

    # 按楼栋筛选
    filtered = client.get(f'{PM_WORK}?dc={TEST_DC}', headers=token_headers).json()['data']
    assert filtered['total'] == 1
    no_hit = client.get(f'{PM_WORK}?dc=DC9', headers=token_headers).json()['data']
    assert no_hit['total'] == 0


def test_code_immutable(client: TestClient, token_headers: dict[str, str]) -> None:
    """PUT 传 code 无效 —— 编号创建后不可改（Update DTO 无该字段）。"""
    created = create_work_item(client, token_headers)
    original = created['code']

    res = client.put(
        f'{PM_WORK}/{created["id"]}',
        headers=token_headers,
        json={'name_cn': '改名了', 'code': 'WK-HACK'},
    )
    assert res.status_code == 200, res.text

    detail = client.get(f'{PM_WORK}/{created["id"]}', headers=token_headers).json()['data']
    assert detail['code'] == original, f'code 被改了：{detail["code"]!r}'
    assert detail['name_cn'] == '改名了'


def test_code_unique_conflict(client: TestClient, token_headers: dict[str, str]) -> None:
    create_work_item(client, token_headers)
    res = client.post(
        PM_WORK,
        headers=token_headers,
        json={'dc': TEST_DC, 'discipline': '给排水', 'name_cn': '另一项', 'code': 'WK-901'},
    )
    assert res.status_code == 409, res.text


def test_delete_is_logical(client: TestClient, token_headers: dict[str, str]) -> None:
    created = create_work_item(client, token_headers)
    res = client.request('DELETE', PM_WORK, headers=token_headers, json={'pks': [created['id']]})
    assert res.status_code == 200, res.text

    assert client.get(f'{PM_WORK}/{created["id"]}', headers=token_headers).status_code == 404
    assert client.get(PM_WORK, headers=token_headers).json()['data']['total'] == 0
