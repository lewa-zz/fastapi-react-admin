"""工单示例测试的共用 fixture（复用 workflow 测试的 helper 模式）。

`client` / `token_headers` 来自顶层 `backend/conftest.py`；这里的 `login` / `ok` / `key`
是本插件自己的（pytest 不会跨目录加载 workflow 的 conftest）。
"""

import asyncio
import uuid

from collections.abc import Callable, Generator
from typing import Any

import pytest

from sqlalchemy import text
from starlette.testclient import TestClient

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.utils.data_migration import DATA_MIGRATION_PK_BASE, add_menu, grant_menu

PASSWORD = '123456'


def key() -> str:
    return uuid.uuid4().hex


def _purge() -> None:
    """硬删本示例产生的数据（工单 + 审批实例 + PYTEST 开头的流程定义）。"""

    async def run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:
                await s.execute(text('DELETE FROM example_work_order'))
                for table in ('wf_ai_assist', 'wf_ai_review', 'wf_cc', 'wf_action_record', 'wf_task', 'wf_instance'):
                    await s.execute(text(f'DELETE FROM {table}'))
                await s.execute(
                    text(
                        'DELETE FROM wf_definition_version WHERE definition_id IN '
                        "(SELECT id FROM wf_definition WHERE code LIKE 'PYTEST%' OR code = 'WORKORDER')"
                    )
                )
                await s.execute(text("DELETE FROM wf_definition WHERE code LIKE 'PYTEST%' OR code = 'WORKORDER'"))
        finally:
            await engine.dispose()

    asyncio.run(run())


def _grant_perms() -> None:
    """补菜单 + 授权（同数据迁移 `example000000menu`，幂等）。

    测试库走 `stamp head`、**不执行数据迁移**，而菜单迁移只在「升级上来的库」上跑，
    所以这里用同一批 helper 手动补上，让发起人 sunqiang（STAFF 角色）能调接口。
    """

    async def run() -> None:
        import redis.asyncio as aioredis

        from backend.core.conf import settings

        # 独立 redis 连接：全局 redis_client 挂在 TestClient 的事件循环上，这里 asyncio.run 是新循环
        cache = aioredis.from_url(
            f'redis://{settings.REDIS_HOST}:{settings.REDIS_PORT}/{settings.REDIS_DATABASE}',
            password=settings.REDIS_PASSWORD or None,
        )
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:

                def grant(sync_session: Any) -> None:
                    conn = sync_session.connection()
                    add_menu(
                        conn,
                        menu_id=2049629108299000301,
                        name='PluginWorkOrder',
                        title='工单任务',
                        parent_name='Project',
                        path='/project/work-order',
                        icon='fe:clipboard-check',
                        menu_type=1,
                        sort=3,
                        display=1,
                    )
                    add_menu(
                        conn,
                        menu_id=2049629108299000302,
                        name='QueryWorkOrder',
                        title='查询',
                        parent_name='PluginWorkOrder',
                        perms='workorder:list',
                        menu_type=2,
                        sort=0,
                    )
                    add_menu(
                        conn,
                        menu_id=2049629108299000303,
                        name='AddWorkOrder',
                        title='发起工单',
                        parent_name='PluginWorkOrder',
                        perms='workorder:add',
                        menu_type=2,
                        sort=1,
                    )
                    grant_menu(
                        conn,
                        row_id=DATA_MIGRATION_PK_BASE + 400_100,
                        role_code='STAFF',
                        menu_name='QueryWorkOrder',
                    )
                    grant_menu(
                        conn,
                        row_id=DATA_MIGRATION_PK_BASE + 400_101,
                        role_code='STAFF',
                        menu_name='AddWorkOrder',
                    )

                await s.run_sync(grant)
            # 权限快照缓存在 Redis（fba:user:*），直接改库不经过服务层不会自动清 ——
            # 不清的话同一批 STAFF 用户之前登录过（别的测试），旧快照没有新授权 → 403
            await cache.delete(*[k async for k in cache.scan_iter('fba:user:*')])
        finally:
            await engine.dispose()
            await cache.aclose()

    asyncio.run(run())


@pytest.fixture(scope='module', autouse=True)
def _clean_data() -> Generator[None, None, None]:
    _purge()
    _grant_perms()
    yield
    _purge()


@pytest.fixture(scope='module')
def login(client: TestClient) -> Callable[[str], dict[str, str]]:
    cache: dict[str, dict[str, str]] = {}

    def _login(username: str) -> dict[str, str]:
        if username not in cache:
            resp = client.post('/auth/login/swagger', params={'username': username, 'password': PASSWORD})
            assert resp.status_code == 200, resp.text
            body = resp.json()
            cache[username] = {'Authorization': f'{body["token_type"]} {body["access_token"]}'}
        return cache[username]

    return _login


def ok(resp: Any) -> Any:
    body = resp.json()
    assert resp.status_code == 200 and body['code'] == 200, resp.text
    return body['data']
