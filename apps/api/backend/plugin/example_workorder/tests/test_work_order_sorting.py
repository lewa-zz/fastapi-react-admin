"""工单列表的排序参数测试。

覆盖 `order_by` / `order` 两个 query 参数的解析、白名单校验和方向校验。
数据直接 INSERT（绕过审批流），只测「列表接口的排序」这一件事。
"""

import asyncio

import pytest

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.example_workorder.model.work_order import WorkOrder
from backend.plugin.example_workorder.tests.conftest import ok

# 用 ASCII 前缀，排序结果不依赖数据库 collation；故意乱序插入，验证排序确实生效
TITLES = ['sort-A', 'sort-C', 'sort-B']


@pytest.fixture(scope='module')
def seed_orders():
    """往测试库插三条工单（只填 title，其余走模型默认值），绕过审批流。"""

    async def run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:
                for title in TITLES:
                    s.add(WorkOrder(title=title))
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_sort_by_title_asc(client, login, seed_orders):
    data = ok(
        client.get(
            '/sys/work-orders',
            params={'order_by': 'title', 'order': 'asc'},
            headers=login('sunqiang'),
        )
    )
    titles = [w['title'] for w in data['items']]
    assert titles == ['sort-A', 'sort-B', 'sort-C']


def test_sort_by_title_desc(client, login, seed_orders):
    data = ok(
        client.get(
            '/sys/work-orders',
            params={'order_by': 'title', 'order': 'desc'},
            headers=login('sunqiang'),
        )
    )
    titles = [w['title'] for w in data['items']]
    assert titles == ['sort-C', 'sort-B', 'sort-A']


def test_invalid_order_by_rejected(client, login):
    resp = client.get('/sys/work-orders', params={'order_by': 'not_a_column'}, headers=login('sunqiang'))
    assert resp.status_code == 422


def test_invalid_order_rejected(client, login):
    resp = client.get('/sys/work-orders', params={'order_by': 'title', 'order': 'sideways'}, headers=login('sunqiang'))
    assert resp.status_code == 422
