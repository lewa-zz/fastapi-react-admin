"""M2 · 改价留痕（T6）—— 改一次价，历史 +1 行，old/new/source_no 正确，材料 in_price/price_source 同步。

两条用例：

- **服务层**：直接调 `price_service.apply_price_change`，验证「old/new/source_no/来源类型」和
  「材料 in_price + price_source 同步」的完整语义 —— 只有这一层能验证 `source_no`（报价单号），
  手工编辑（HTTP 路径）没有单号
- **接口层**：`PUT /sys/materials/{pk}` 改 `in_price` → 历史 +1（source_type=MANUAL、source_no 空），
  材料 `in_price` / `price_source` 跟着变 —— 验证服务真的接进了写路径，不是只在测试里被调

⚠️ 收尾硬删 `pm_material` + `pm_price_history`：接口的删除是逻辑删除，唯一约束还占着。
"""

import asyncio

from collections.abc import Iterator
from decimal import Decimal

import pytest

from sqlalchemy import text
from starlette.testclient import TestClient

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.service.price_service import IN_PRICE, price_service

PM_MATERIALS = '/sys/materials'

MATERIAL = {
    'source_id': 900101,
    'kind': 'PLC',
    'category': 'BMS控制柜',
    'name_cn': '测试控制器',
    'name_en': 'Test Controller',
    'unit': '台/件',
}


def purge() -> None:
    """硬删两张表：接口的删除是逻辑删除，唯一约束还占着。"""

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
    body = res.json()
    assert body['code'] == 200, body
    return body['data']


# ─── T6a：服务层 —— old/new/source_no 正确，材料同步 ─────────────────────────────


def test_price_service_records_old_new_and_source_no() -> None:
    """改一次价：历史 +1 行，old/new/source_no/source_type 正确，材料 in_price/price_source 同步

    用「来源 = QUOTE + 单号」验证 `source_no` 真的落库 —— 这是手工编辑路径（MANUAL，无单号）
    覆盖不到的字段。
    """

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                material = PmMaterial(
                    kind='PLC',
                    category='BMS控制柜',
                    name_cn='测试控制器',
                    name_en='Test Controller',
                    unit='台/件',
                    code='MAT-001',
                    in_price=Decimal('100.0000'),
                )
                db.add(material)
                await db.flush()

                history = await price_service.apply_price_change(
                    db,
                    material=material,
                    field=IN_PRICE,
                    new_value=Decimal('120.0000'),
                    source_type='QUOTE',
                    source_no='BKK03-DC2-DRT-QIN-001',
                    operator_id=2049629108299000999,
                    operator_name='测试员',
                )

                assert history.material_id == material.id
                assert history.field == 'in_price'
                assert history.old_value == Decimal('100.0000')
                assert history.new_value == Decimal('120.0000')
                assert history.source_type == 'QUOTE'
                assert history.source_no == 'BKK03-DC2-DRT-QIN-001'
                assert history.operator_name == '测试员'
                # 材料被就地同步：in_price 换成新值，price_source 换成来源类型
                assert material.in_price == Decimal('120.0000')
                assert material.price_source == 'QUOTE'
        finally:
            await engine.dispose()

    asyncio.run(_run())


# ─── T6b：接口层 —— PUT 改 in_price 写历史 ───────────────────────────────────────


def test_update_material_in_price_writes_history(client: TestClient, token_headers: dict[str, str]) -> None:
    """手工改报入价 → 历史 +1 行（MANUAL），材料 in_price / price_source 同步"""
    created = create_material(client, token_headers, in_price='100.0000')
    assert created['price_source'] is None

    res = client.put(f'{PM_MATERIALS}/{created["id"]}', headers=token_headers, json={'in_price': '120.0000'})
    assert res.status_code == 200, res.text
    assert res.json()['code'] == 200

    prices = client.get(f'{PM_MATERIALS}/{created["id"]}/prices', headers=token_headers).json()['data']
    assert len(prices) == 1, f'改价后历史应 +1 行，实际 {len(prices)} 行'
    row = prices[0]
    assert Decimal(str(row['old_value'])) == Decimal('100.0000')
    assert Decimal(str(row['new_value'])) == Decimal('120.0000')
    assert row['field'] == 'in_price'
    assert row['source_type'] == 'MANUAL'
    assert row['source_no'] is None
    # 操作人来自登录态（admin），不是空 —— 审计链要有「谁改的」
    assert row['operator_name']

    detail = client.get(f'{PM_MATERIALS}/{created["id"]}', headers=token_headers).json()['data']
    assert Decimal(str(detail['in_price'])) == Decimal('120.0000')
    assert detail['price_source'] == 'MANUAL'


def test_update_material_without_price_change_writes_no_history(
    client: TestClient, token_headers: dict[str, str]
) -> None:
    """改别的字段（不改 in_price）不该写历史 —— 只有价格真的变了才留痕"""
    created = create_material(client, token_headers, in_price='100.0000')

    res = client.put(f'{PM_MATERIALS}/{created["id"]}', headers=token_headers, json={'name_cn': '改名不改价'})
    assert res.status_code == 200, res.text

    prices = client.get(f'{PM_MATERIALS}/{created["id"]}/prices', headers=token_headers).json()['data']
    assert prices == [], '没改价却写了历史'

    detail = client.get(f'{PM_MATERIALS}/{created["id"]}', headers=token_headers).json()['data']
    assert detail['price_source'] is None, '没改价不该动 price_source'


def test_material_price_history_of_unknown_material_is_404(client: TestClient, token_headers: dict[str, str]) -> None:
    res = client.get(f'{PM_MATERIALS}/2049629108299009999/prices', headers=token_headers)
    assert res.status_code == 404, res.text
