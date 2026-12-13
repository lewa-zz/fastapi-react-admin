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

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from sqlalchemy import select, text

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.model.price_history import PmPriceHistory
from backend.plugin.pm.model import PmQuote, PmWorkItem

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
                await db.execute(text('DELETE FROM pm_price_history'))
                await db.execute(text('DELETE FROM pm_material'))
                await db.execute(text('DELETE FROM pm_work_item'))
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


# ─── 明细行 CRUD（报入 / 报出通用，SENT 后锁定）──────────────────────────────────


def seed_material(
    *,
    code: str,
    name_cn: str,
    in_price: str,
    spec: str | None = None,
    brand: str | None = None,
    unit: str = '台/件',
) -> int:
    """直接 DB 建一条材料（HTTP 建材料要走权限，种数据更快）。"""

    async def _run() -> int:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                material = PmMaterial(
                    kind='PLC',
                    category='BMS控制柜',
                    name_cn=name_cn,
                    name_en=name_cn,
                    unit=unit,
                    in_price=Decimal(in_price),
                    code=code,
                    spec=spec,
                    brand=brand,
                )
                db.add(material)
                await db.flush()
                return material.id
        finally:
            await engine.dispose()

    return asyncio.run(_run())


def seed_work_item(*, code: str, name_cn: str, in_price: str, unit: str = '米') -> int:
    """直接 DB 建一条工作量项。"""

    async def _run() -> int:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                work = PmWorkItem(code=code, name_cn=name_cn, unit=unit, in_price=Decimal(in_price))
                db.add(work)
                await db.flush()
                return work.id
        finally:
            await engine.dispose()

    return asyncio.run(_run())


def set_quote_status(quote_id: str, status: str) -> None:
    """直接 DB 把报价单状态改成指定值（绕过 confirm / send 的副作用）。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                quote = await db.get(PmQuote, int(quote_id))
                quote.status = status
                await db.flush()
        finally:
            await engine.dispose()

    asyncio.run(_run())


def list_price_history(source_id: str) -> list[dict]:
    """按来源行 ID 读 `pm_price_history`（改价留痕）。"""

    async def _run() -> list[dict]:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                rows = (
                    await db.scalars(select(PmPriceHistory).where(PmPriceHistory.source_id == int(source_id)))
                ).all()
                return [
                    {
                        'field': r.field,
                        'source_type': r.source_type,
                        'source_no': r.source_no,
                        'material_id': r.material_id,
                        'work_item_id': r.work_item_id,
                        'old_value': r.old_value,
                        'new_value': r.new_value,
                    }
                    for r in rows
                ]
        finally:
            await engine.dispose()

    return asyncio.run(_run())


def add_item(client: TestClient, headers: dict[str, str], quote_id: str, **body: object) -> dict:
    res = client.post(f'{PM_QUOTE}/{quote_id}/items', headers=headers, json=body)
    assert res.status_code == 200, res.text
    return res.json()['data']


# ─── 报入单加行（选材料 / 选工作量 / 纯手动）──────────────────────────────────────


def test_add_in_item_with_material_copies_snapshots(client: TestClient, token_headers: dict[str, str]) -> None:
    """选材料：快照从 pm_material 带出，unit_price 没传用 in_price，合计重算。"""
    material_id = seed_material(
        code='MAT-801', name_cn='测试材料', spec='规格X', brand='品牌Y', unit='台/件', in_price='100.0000'
    )
    quote = create_quote(client, token_headers)

    item = add_item(client, token_headers, quote['id'], material_id=material_id, qty='2')
    assert item['item_type'] == 'MATERIAL'
    assert item['code_snapshot'] == 'MAT-801'
    assert item['name_snapshot'] == '测试材料'
    assert item['spec_snapshot'] == '规格X'
    assert item['brand_snapshot'] == '品牌Y'
    assert item['unit'] == '台/件'
    assert item['material_id'] == str(material_id)
    assert item['work_item_id'] is None
    assert Decimal(item['unit_price']) == Decimal('100.0000'), '没传价 → 用材料 in_price'
    assert Decimal(item['in_price_snapshot']) == Decimal('100.0000')
    assert Decimal(item['amount']) == Decimal('200.0000')

    detail = client.get(f'{PM_QUOTE}/{quote["id"]}', headers=token_headers).json()['data']
    assert Decimal(detail['total_amount']) == Decimal('200.0000'), '加行后合计 = 行金额之和'


def test_add_in_item_with_work_item_copies_snapshots(client: TestClient, token_headers: dict[str, str]) -> None:
    """选工作量：快照从 pm_work_item 带出，item_type=WORK，传了价就用传的。"""
    work_id = seed_work_item(code='WK-801', name_cn='桥架安装', in_price='80.0000', unit='米')
    quote = create_quote(client, token_headers)

    item = add_item(client, token_headers, quote['id'], work_item_id=work_id, qty='3', labor_unit_price='90.0000')
    assert item['item_type'] == 'WORK'
    assert item['code_snapshot'] == 'WK-801'
    assert item['name_snapshot'] == '桥架安装'
    assert item['unit'] == '米'
    assert item['work_item_id'] == str(work_id)
    assert item['material_id'] is None
    assert item['in_price_snapshot'] is None, '人工行没有材料快照'
    assert Decimal(item['labor_in_price_snapshot']) == Decimal('80.0000'), '人工报入价快照'
    assert Decimal(item['labor_unit_price']) == Decimal('90.0000'), '传了人工价 → 用传的'
    assert Decimal(item['unit_price']) == Decimal('90.0000'), '综合价 = 材料 0 + 人工 90'
    assert Decimal(item['amount']) == Decimal('270.0000')


def test_add_in_item_manual_uses_body_fields(client: TestClient, token_headers: dict[str, str]) -> None:
    """纯手动：直接用 body 的 name/spec/brand/unit/qty/unit_price，item_type 可空。"""
    quote = create_quote(client, token_headers)

    item = add_item(
        client,
        token_headers,
        quote['id'],
        name='人工项',
        spec='规格A',
        brand='品牌B',
        unit='项',
        qty='5',
        material_unit_price='8.0000',
        labor_unit_price='4.5000',
    )
    assert item['item_type'] is None, '纯手动行 item_type 可空（待确认）'
    assert item['name_snapshot'] == '人工项'
    assert item['spec_snapshot'] == '规格A'
    assert item['brand_snapshot'] == '品牌B'
    assert item['unit'] == '项'
    assert item['material_id'] is None
    assert item['work_item_id'] is None
    assert Decimal(item['material_unit_price']) == Decimal('8.0000')
    assert Decimal(item['labor_unit_price']) == Decimal('4.5000')
    assert Decimal(item['unit_price']) == Decimal('12.5000'), '综合价 = 材料 + 人工'
    assert Decimal(item['amount']) == Decimal('62.5000')


def test_add_item_requires_name_or_source(client: TestClient, token_headers: dict[str, str]) -> None:
    """material_id / work_item_id / name 至少给一样，否则 400。"""
    quote = create_quote(client, token_headers)
    res = client.post(f'{PM_QUOTE}/{quote["id"]}/items', headers=token_headers, json={'qty': '1'})
    assert res.status_code == 400, res.text


# ─── 改行：改名称 / 数量 / 改价写历史 ─────────────────────────────────────────────


def test_update_item_changes_snapshot_qty_and_writes_price_history(
    client: TestClient, token_headers: dict[str, str]
) -> None:
    """改名称 / 数量直改快照；改价写 pm_price_history（source_no=单号）。"""
    material_id = seed_material(code='MAT-802', name_cn='改价材料', in_price='100.0000')
    quote = create_quote(client, token_headers)
    item = add_item(client, token_headers, quote['id'], material_id=material_id, qty='2')

    # 改名称 + 数量 → amount 重算
    res = client.put(
        f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'name': '改名了', 'qty': '3'}
    )
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['name_snapshot'] == '改名了'
    assert Decimal(updated['qty']) == Decimal('3.0000')
    assert Decimal(updated['amount']) == Decimal('300.0000'), '3 × 100'

    # 改材料价 → 写历史（in_price）
    res = client.put(
        f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'material_unit_price': '120.0000'}
    )
    assert res.status_code == 200, res.text
    assert Decimal(res.json()['data']['material_unit_price']) == Decimal('120.0000')
    assert Decimal(res.json()['data']['unit_price']) == Decimal('120.0000'), '综合价 = 材料 120 + 人工 0'

    history = list_price_history(item['id'])
    assert len(history) == 1, '材料行改价写一条历史'
    assert history[0]['source_type'] == 'QUOTE'
    assert history[0]['source_no'] == quote['quote_no'], 'source_no = 报价单号'
    assert history[0]['field'] == 'in_price'
    assert history[0]['material_id'] == material_id
    assert Decimal(history[0]['old_value']) == Decimal('100.0000')
    assert Decimal(history[0]['new_value']) == Decimal('120.0000')


def test_update_manual_item_price_writes_no_history(client: TestClient, token_headers: dict[str, str]) -> None:
    """纯手动行（无主数据）改价不写历史。"""
    quote = create_quote(client, token_headers)
    item = add_item(client, token_headers, quote['id'], name='手动项', qty='1', material_unit_price='10.0000')

    res = client.put(
        f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'material_unit_price': '99.0000'}
    )
    assert res.status_code == 200, res.text
    assert list_price_history(item['id']) == [], '无主数据可挂，不写历史'


def test_update_item_type_to_material_keeps_manual_source_empty(
    client: TestClient, token_headers: dict[str, str]
) -> None:
    """纯手动行（待确认）改 item_type=MATERIAL：保留空主数据，不强制挂材料。"""
    quote = create_quote(client, token_headers)
    item = add_item(client, token_headers, quote['id'], name='手动项', qty='1', unit_price='10.0000')
    assert item['item_type'] is None

    res = client.put(
        f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'item_type': 'MATERIAL'}
    )
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['item_type'] == 'MATERIAL'
    assert updated['material_id'] is None, '纯手动行改成 MATERIAL 不强制挂材料'
    assert updated['work_item_id'] is None


def test_update_item_type_to_work_keeps_manual_source_empty(client: TestClient, token_headers: dict[str, str]) -> None:
    """纯手动行改 item_type=WORK：保留空主数据。"""
    quote = create_quote(client, token_headers)
    item = add_item(client, token_headers, quote['id'], name='手动项', qty='1', unit_price='10.0000')

    res = client.put(f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'item_type': 'WORK'})
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['item_type'] == 'WORK'
    assert updated['material_id'] is None
    assert updated['work_item_id'] is None


def test_update_item_type_to_empty_clears_master_data(client: TestClient, token_headers: dict[str, str]) -> None:
    """材料行改 item_type 为空（'' / None → 待确认）：material_id / work_item_id 一并清空。"""
    quote = create_quote(client, token_headers)
    mat_a = seed_material(code='MAT-804', name_cn='改类型材料A', in_price='100.0000')
    mat_b = seed_material(code='MAT-805', name_cn='改类型材料B', in_price='100.0000')
    item_a = add_item(client, token_headers, quote['id'], material_id=mat_a, qty='1')
    item_b = add_item(client, token_headers, quote['id'], material_id=mat_b, qty='1')
    assert item_a['material_id'] == str(mat_a)

    # 空串 → 待确认
    res = client.put(f'{PM_QUOTE}/{quote["id"]}/items/{item_a["id"]}', headers=token_headers, json={'item_type': ''})
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['item_type'] is None, '空串归一成 None（待确认）'
    assert updated['material_id'] is None, '待确认 = 未归主数据，material_id 清空'
    assert updated['work_item_id'] is None
    assert updated['name_snapshot'] == '改类型材料A', '快照保留，历史单据不变'

    # 显式 null → 待确认
    res = client.put(f'{PM_QUOTE}/{quote["id"]}/items/{item_b["id"]}', headers=token_headers, json={'item_type': None})
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['item_type'] is None
    assert updated['material_id'] is None, '传 null 同样清空主数据'
    assert updated['work_item_id'] is None


# ─── 删行：软删 + 重算 line_no / total_amount ────────────────────────────────────


def test_delete_items_soft_deletes_and_recalcs(client: TestClient, token_headers: dict[str, str]) -> None:
    """软删行 → 行列表少一行、line_no 重排、合计重算。"""
    material_id = seed_material(code='MAT-803', name_cn='删除材料', in_price='100.0000')
    quote = create_quote(client, token_headers)
    first = add_item(client, token_headers, quote['id'], material_id=material_id, qty='2')  # 200
    second = add_item(client, token_headers, quote['id'], name='手动项', qty='1', material_unit_price='50.0000')  # 50

    res = client.request(
        'DELETE', f'{PM_QUOTE}/{quote["id"]}/items', headers=token_headers, json={'pks': [first['id']]}
    )
    assert res.status_code == 200, res.text

    items = client.get(f'{PM_QUOTE}/{quote["id"]}/items', headers=token_headers).json()['data']
    assert len(items) == 1
    assert items[0]['id'] == second['id']
    assert items[0]['line_no'] == 1, '删行后 line_no 重排 1..N'

    detail = client.get(f'{PM_QUOTE}/{quote["id"]}', headers=token_headers).json()['data']
    assert Decimal(detail['total_amount']) == Decimal('50.0000'), '删行后合计重算'


# ─── 状态机：DRAFT / CONFIRMED 放行，SENT 锁定 ────────────────────────────────────


def test_confirmed_quote_still_allows_item_crud(client: TestClient, token_headers: dict[str, str]) -> None:
    """CONFIRMED 仍可增删改明细行。"""
    material_id = seed_material(code='MAT-804', name_cn='确认材料', in_price='100.0000')
    quote = create_quote(client, token_headers)
    item = add_item(client, token_headers, quote['id'], material_id=material_id, qty='1')
    set_quote_status(quote['id'], 'CONFIRMED')

    # 增
    added = add_item(client, token_headers, quote['id'], name='确认后加行', qty='1', unit_price='20.0000')
    assert added['name_snapshot'] == '确认后加行'

    # 改
    res = client.put(f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'qty': '9'})
    assert res.status_code == 200, res.text
    assert Decimal(res.json()['data']['qty']) == Decimal('9.0000')

    # 删
    res = client.request(
        'DELETE', f'{PM_QUOTE}/{quote["id"]}/items', headers=token_headers, json={'pks': [added['id']]}
    )
    assert res.status_code == 200, res.text


def test_sent_quote_blocks_item_crud_with_400(client: TestClient, token_headers: dict[str, str]) -> None:
    """SENT 后增删改一律 400，文案「已发送」。"""
    material_id = seed_material(code='MAT-805', name_cn='发送材料', in_price='100.0000')
    quote = create_quote(client, token_headers)
    item = add_item(client, token_headers, quote['id'], material_id=material_id, qty='1')
    set_quote_status(quote['id'], 'SENT')

    res = client.post(f'{PM_QUOTE}/{quote["id"]}/items', headers=token_headers, json={'name': 'x'})
    assert res.status_code == 400, res.text
    assert '已发送' in res.json()['msg']

    res = client.put(f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'name': 'y'})
    assert res.status_code == 400, res.text

    res = client.request('DELETE', f'{PM_QUOTE}/{quote["id"]}/items', headers=token_headers, json={'pks': [item['id']]})
    assert res.status_code == 400, res.text


# ─── 报出单：加行 / 改行（price_changed）/ 删行 ────────────────────────────────────


def test_out_quote_add_update_delete(client: TestClient, token_headers: dict[str, str]) -> None:
    """报出单加行（不自动套加价率）、改价 price_changed=True + out_price 历史、删行。"""
    material_id = seed_material(code='MAT-806', name_cn='报出材料', in_price='100.0000')
    quote = create_quote(client, token_headers, direction='OUT')

    # 加行：报出价手动填，in_price_snapshot 取主数据 in_price，markup_rate 不自动算
    item = add_item(
        client, token_headers, quote['id'], material_id=material_id, qty='2', material_unit_price='150.0000'
    )
    assert Decimal(item['material_unit_price']) == Decimal('150.0000'), '材料价就是报出价'
    assert Decimal(item['unit_price']) == Decimal('150.0000'), '综合价 = 材料 150 + 人工 0'
    assert Decimal(item['in_price_snapshot']) == Decimal('100.0000')
    assert item['markup_rate'] is None, '不自动套加价率'
    assert item['price_changed'] is False

    # 改材料价 → price_changed=True + out_price 历史
    res = client.put(
        f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'material_unit_price': '180.0000'}
    )
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['price_changed'] is True
    assert Decimal(updated['material_unit_price']) == Decimal('180.0000')
    assert Decimal(updated['unit_price']) == Decimal('180.0000')
    history = list_price_history(item['id'])
    assert len(history) == 1
    assert history[0]['field'] == 'out_price', '报出单改的是报出价'

    # 删行
    res = client.request('DELETE', f'{PM_QUOTE}/{quote["id"]}/items', headers=token_headers, json={'pks': [item['id']]})
    assert res.status_code == 200, res.text
    items = client.get(f'{PM_QUOTE}/{quote["id"]}/items', headers=token_headers).json()['data']
    assert items == []


# ─── M5.2b：两列价（材料单价 + 人工单价）─────────────────────────────────────────


def test_update_labor_price_writes_work_item_history(client: TestClient, token_headers: dict[str, str]) -> None:
    """改人工价 → pm_price_history(work_item_id 非空、material_id 空) + 综合价重算。"""
    work_id = seed_work_item(code='WK-802', name_cn='人工改价项', in_price='80.0000')
    quote = create_quote(client, token_headers)
    item = add_item(client, token_headers, quote['id'], work_item_id=work_id, qty='2', labor_unit_price='90.0000')
    assert Decimal(item['labor_unit_price']) == Decimal('90.0000')

    res = client.put(
        f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'labor_unit_price': '100.0000'}
    )
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert Decimal(updated['labor_unit_price']) == Decimal('100.0000')
    assert Decimal(updated['unit_price']) == Decimal('100.0000'), '综合价 = 材料 0 + 人工 100'

    history = list_price_history(item['id'])
    assert len(history) == 1
    assert history[0]['field'] == 'in_price', '报入单改的是报入价'
    assert history[0]['material_id'] is None, '人工行历史 material_id 空'
    assert history[0]['work_item_id'] == work_id, '人工行历史挂 work_item_id'
    assert Decimal(history[0]['old_value']) == Decimal('90.0000')
    assert Decimal(history[0]['new_value']) == Decimal('100.0000')


def test_item_type_to_material_clears_labor_price_columns(client: TestClient, token_headers: dict[str, str]) -> None:
    """item_type 改 MATERIAL：清人工侧（labor_unit_price / labor_match_state / labor_in_price_snapshot）。"""
    quote = create_quote(client, token_headers)
    item = add_item(
        client,
        token_headers,
        quote['id'],
        name='手动项',
        qty='1',
        material_unit_price='10.0000',
        labor_unit_price='5.0000',
    )
    assert Decimal(item['labor_unit_price']) == Decimal('5.0000')

    res = client.put(
        f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'item_type': 'MATERIAL'}
    )
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['item_type'] == 'MATERIAL'
    assert updated['labor_unit_price'] is None, '改材料清人工价'
    assert updated['labor_match_state'] is None
    assert updated['labor_in_price_snapshot'] is None
    assert Decimal(updated['material_unit_price']) == Decimal('10.0000'), '材料价保留'
    assert Decimal(updated['unit_price']) == Decimal('10.0000'), '综合价 = 材料 10 + 人工 0'


def test_item_type_to_work_clears_material_price_columns(client: TestClient, token_headers: dict[str, str]) -> None:
    """item_type 改 WORK：清材料侧（material_unit_price / match_state / in_price_snapshot）。"""
    quote = create_quote(client, token_headers)
    item = add_item(
        client,
        token_headers,
        quote['id'],
        name='手动项',
        qty='1',
        material_unit_price='10.0000',
        labor_unit_price='5.0000',
    )

    res = client.put(f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'item_type': 'WORK'})
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['item_type'] == 'WORK'
    assert updated['material_unit_price'] is None, '改人工清材料价'
    assert updated['match_state'] is None
    assert updated['in_price_snapshot'] is None
    assert Decimal(updated['labor_unit_price']) == Decimal('5.0000'), '人工价保留'
    assert Decimal(updated['unit_price']) == Decimal('5.0000'), '综合价 = 材料 0 + 人工 5'


def test_item_type_to_empty_clears_both_price_columns(client: TestClient, token_headers: dict[str, str]) -> None:
    """item_type 改空（待确认）：两列价 + 两个匹配状态 + 主数据全清，金额留空。"""
    work_id = seed_work_item(code='WK-803', name_cn='清两列项', in_price='80.0000')
    quote = create_quote(client, token_headers)
    item = add_item(client, token_headers, quote['id'], work_item_id=work_id, qty='2')
    assert Decimal(item['labor_unit_price']) == Decimal('80.0000')

    res = client.put(f'{PM_QUOTE}/{quote["id"]}/items/{item["id"]}', headers=token_headers, json={'item_type': ''})
    assert res.status_code == 200, res.text
    updated = res.json()['data']
    assert updated['item_type'] is None
    assert updated['material_unit_price'] is None
    assert updated['labor_unit_price'] is None
    assert updated['match_state'] is None
    assert updated['labor_match_state'] is None
    assert updated['in_price_snapshot'] is None
    assert updated['labor_in_price_snapshot'] is None
    assert updated['material_id'] is None
    assert updated['work_item_id'] is None
    assert updated['unit_price'] is None, '金额留空进待确认'
