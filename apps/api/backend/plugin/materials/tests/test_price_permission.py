"""M2 · 金额权限（T8）—— 无 `pm:price:view` 的角色查材料，价格字段返回 null（后端返 null，不是前端遮）。

判据和「断言没有之前先断言有」一个道理：

- **admin（超管）能看到金额**：`in_price` / `out_price` / `market_price` 非 null，
  证明「数据本身有值、掩码是后来盖上去的」，不是材料本来就没填
- **没有 `pm:price:view` 的角色**：这三个字段返回 null，但 `price` / `contract_price`
  （合同口径，方案 §6 不在掩码范围）**照旧可见** —— 证明掩码是精确的，不是「无权限就全空」

⚠️ 建的用户/角色直连库写（同 `test_user_delete.py` 的 `accounts` fixture）：接口建用户
只会给一个「已有菜单的角色」，没法精确控制「有 list 无 price:view」。
"""

import asyncio
import uuid

from collections.abc import Iterator
from decimal import Decimal

import bcrypt
import pytest

from sqlalchemy import delete, insert, select, text
from starlette.testclient import TestClient

from backend.app.admin.model import Menu, Role, User, role_menu, user_role
from backend.app.admin.utils.password_security import get_hash_password
from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url

PM_MATERIALS = '/sys/materials'
PASSWORD = 'Px@123456'

MATERIAL = {
    'source_id': 900102,
    'kind': 'PLC',
    'category': 'BMS控制柜',
    'name_cn': '测试控制器',
    'name_en': 'Test Controller',
    'unit': '台/件',
    'price': '200.0000',
    'contract_price': '600.0000',
    'in_price': '100.0000',
    'out_price': '150.0000',
    'market_price': '130.0000',
}


def purge() -> None:
    """硬删 pm_material / pm_price_history。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        session_maker = create_database_async_session(engine)
        try:
            async with session_maker.begin() as session:
                await session.execute(text('DELETE FROM pm_price_history'))
                await session.execute(text('DELETE FROM pm_material'))
        finally:
            await engine.dispose()

    asyncio.run(_run())


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    purge()
    yield
    purge()


def create_material(client: TestClient, headers: dict[str, str], **overrides: object) -> dict:
    payload = {**MATERIAL, **overrides}
    res = client.post(PM_MATERIALS, headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()['data']


# ─── 造一个「有 pm:material:list、没有 pm:price:view」的账号 ─────────────────────


@pytest.fixture
def price_hidden_headers(client: TestClient) -> Iterator[dict[str, str]]:
    """登录一个有 `pm:material:list` 但**没有** `pm:price:view` 的角色。

    建角色 / 用户直连库（同 `test_user_delete.py`），收尾硬删。用户名带 uuid 后缀，
    避免「上次运行残留的软删行」和这一次撞唯一键。
    """
    suffix = uuid.uuid4().hex[:10]
    username = f'pm_noprice_{suffix}'
    role_code = f'NOPRICE{suffix.upper()}'

    async def _run_setup() -> tuple[int, int, int | None]:
        engine = create_database_async_engine(get_database_url(unittest=True))
        session_maker = create_database_async_session(engine)
        try:
            async with session_maker.begin() as db:
                from backend.app.admin.model import Dept

                dept_id = await db.scalar(select(Dept.id).where(Dept.deleted == 0, Dept.status == 1).order_by(Dept.id))
                list_menu = await db.scalar(select(Menu).where(Menu.perms == 'pm:material:list'))
                assert list_menu is not None, '种子里没有 pm:material:list 菜单'
                role = Role(code=role_code, name=f'无价格权限-{suffix}', is_filter_scopes=False)
                db.add(role)
                await db.flush()
                await db.execute(insert(role_menu), [{'role_id': role.id, 'menu_id': list_menu.id}])
                salt = bcrypt.gensalt()
                hashed = get_hash_password(PASSWORD, salt)
                user = User(
                    username=username,
                    nickname='无价格权限',
                    password=hashed,
                    salt=salt,
                    dept_id=dept_id,
                    is_staff=True,
                    is_superuser=False,
                )
                db.add(user)
                await db.flush()
                await db.execute(insert(user_role).values(user_id=user.id, role_id=role.id))
                return user.id, role.id, dept_id
        finally:
            await engine.dispose()

    user_id, role_id, _dept_id = asyncio.run(_run_setup())

    login = client.post('/auth/login/swagger', params={'username': username, 'password': PASSWORD})
    assert login.status_code == 200, login.text
    yield {'Authorization': f'Bearer {login.json()["access_token"]}'}

    async def _cleanup() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        session_maker = create_database_async_session(engine)
        try:
            async with session_maker.begin() as db:
                await db.execute(delete(user_role).where(user_role.c.user_id == user_id))
                await db.execute(delete(User).where(User.id == user_id))
                await db.execute(delete(role_menu).where(role_menu.c.role_id == role_id))
                await db.execute(delete(Role).where(Role.id == role_id))
        finally:
            await engine.dispose()

    asyncio.run(_cleanup())


# ─── T8 ───────────────────────────────────────────────────────────────────────────


def test_admin_sees_amounts_but_price_hidden_role_gets_null(
    client: TestClient, token_headers: dict[str, str], price_hidden_headers: dict[str, str]
) -> None:
    """同一个材料：admin 看得到价格，无 `pm:price:view` 的角色拿到 null（合同价照旧可见）"""
    created = create_material(client, token_headers)
    pk = created['id']

    # 先断言「有」：admin（超管）看到全部金额，证明数据本身有值
    admin_detail = client.get(f'{PM_MATERIALS}/{pk}', headers=token_headers).json()['data']
    assert Decimal(str(admin_detail['in_price'])) == Decimal('100.0000')
    assert Decimal(str(admin_detail['out_price'])) == Decimal('150.0000')
    assert Decimal(str(admin_detail['market_price'])) == Decimal('130.0000')

    # 无 pm:price:view → 三个价格字段为 null，合同口径 price/contract_price 照旧
    hidden_detail = client.get(f'{PM_MATERIALS}/{pk}', headers=price_hidden_headers).json()['data']
    assert hidden_detail['in_price'] is None
    assert hidden_detail['out_price'] is None
    assert hidden_detail['market_price'] is None
    assert Decimal(str(hidden_detail['price'])) == Decimal('200.0000')
    assert Decimal(str(hidden_detail['contract_price'])) == Decimal('600.0000')


def test_price_hidden_role_gets_null_amounts_in_list_too(
    client: TestClient, token_headers: dict[str, str], price_hidden_headers: dict[str, str]
) -> None:
    """列表接口同样掩码 —— 不是只有详情那一条路径"""
    create_material(client, token_headers)

    page = client.get(PM_MATERIALS, headers=price_hidden_headers).json()['data']
    assert page['total'] == 1
    item = page['items'][0]
    assert item['in_price'] is None
    assert item['out_price'] is None
    assert item['market_price'] is None
    assert Decimal(str(item['price'])) == Decimal('200.0000')


def test_price_hidden_role_cannot_open_price_history(
    client: TestClient, token_headers: dict[str, str], price_hidden_headers: dict[str, str]
) -> None:
    """价格历史是金额明细，无 `pm:price:view` 直接 403（硬闸，不是掩码）"""
    created = create_material(client, token_headers)

    res = client.get(f'{PM_MATERIALS}/{created["id"]}/prices', headers=price_hidden_headers)
    assert res.status_code == 403, res.text
