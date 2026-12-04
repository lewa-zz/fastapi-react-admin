"""客户列表的排序参数测试：order_by / order 白名单 + 方向校验（服务端排序）。"""

import pytest

from starlette.testclient import TestClient

BASE = '/crm/customers'
NAMES = ['sort-A', 'sort-C', 'sort-B']


@pytest.fixture
def seeded(client: TestClient, token_headers: dict[str, str]):
    pks: list[int] = []
    for name in NAMES:
        assert client.post(BASE, headers=token_headers, json={'name': name, 'level': 1}).json()['code'] == 200
        items = client.get(BASE, headers=token_headers, params={'name': name}).json()['data']['items']
        pks.append(int(items[0]['id']))
    yield
    client.request('DELETE', BASE, headers=token_headers, json={'pks': pks})


def _sorted_names(client: TestClient, token_headers: dict[str, str], order_by: str, order: str) -> list[str]:
    items = client.get(BASE, headers=token_headers, params={'order_by': order_by, 'order': order}).json()['data'][
        'items'
    ]
    return [i['name'] for i in items if i['name'].startswith('sort-')]


def test_sort_by_name_asc(client: TestClient, token_headers: dict[str, str], seeded) -> None:
    assert _sorted_names(client, token_headers, 'name', 'asc') == ['sort-A', 'sort-B', 'sort-C']


def test_sort_by_name_desc(client: TestClient, token_headers: dict[str, str], seeded) -> None:
    assert _sorted_names(client, token_headers, 'name', 'desc') == ['sort-C', 'sort-B', 'sort-A']


def test_invalid_order_by_rejected(client: TestClient, token_headers: dict[str, str], seeded) -> None:
    res = client.get(BASE, headers=token_headers, params={'order_by': 'not_a_column'})
    assert res.status_code == 422


def test_invalid_order_rejected(client: TestClient, token_headers: dict[str, str], seeded) -> None:
    res = client.get(BASE, headers=token_headers, params={'order_by': 'name', 'order': 'sideways'})
    assert res.status_code == 422


def test_sql_injection_order_by_rejected(client: TestClient, token_headers: dict[str, str], seeded) -> None:
    """order_by 白名单精确匹配，任何非白名单值（含注入 payload）都 422，不落 SQL。"""
    payloads = [
        'id; DROP TABLE crm_customer',
        "id' OR '1'='1",
        'id desc, (select 1)',
        'id); DROP TABLE crm_customer;--',
        'id/**/union/**/select',
        'name; SELECT pg_sleep(10)',
    ]
    for payload in payloads:
        res = client.get(BASE, headers=token_headers, params={'order_by': payload})
        assert res.status_code == 422, f'order_by={payload!r} 应 422，实际 {res.status_code}'


def test_sql_injection_order_rejected(client: TestClient, token_headers: dict[str, str], seeded) -> None:
    """order 只接受 asc/desc，注入 payload 一律 422。"""
    payloads = ['desc; DROP TABLE', "desc'--", 'desc, (select 1)']
    for payload in payloads:
        res = client.get(BASE, headers=token_headers, params={'order_by': 'name', 'order': payload})
        assert res.status_code == 422, f'order={payload!r} 应 422，实际 {res.status_code}'
