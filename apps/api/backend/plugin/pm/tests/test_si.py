"""M3 · SI 指令单：CRUD + 编号格式 + T4（号不可改）+ 归档 + 附件。

- **路径是 `/api/v1/sys/pm/si*`**（扩展级插件，prefix="/pm" 挂在 /sys 下，同 doc-seq）
- **T4 号不可改**：创建后 `PUT` 传 `si_no` 无效 —— 编号由后端在创建事务里生成，
  Update DTO 里根本没有 `si_no` 字段，pydantic 直接忽略
- 附件上传走 `file_service.upload`（存储：本地 / 对象），`pm_si_file` 记 `file_id` + 快照名

⚠️ 确认 / 下发会触发发信，发信的 mock 放在 `test_mail.py`（T11）。这里只测不碰邮件路径的
归档 + 附件 + 纯 CRUD，避免真连 SMTP。
"""

from __future__ import annotations

import asyncio
import re

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from sqlalchemy import text

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.pm.model import PmQuote, PmSi
from backend.plugin.pm.service.si_service import pm_si_service

if TYPE_CHECKING:
    from collections.abc import Iterator

    from starlette.testclient import TestClient

PM_SI = '/sys/pm/si'

#: 独立的假 DC，避开 doc_seq 测试的 DCT 与种子的 DC1–DC5
TEST_DC = 'DCS'


def purge() -> None:
    """硬删 pm_si / pm_si_file / pm_party / pm_mail_log + 假 DC 的序列行 + 测试上传的 sys_file。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        session_maker = create_database_async_session(engine)
        try:
            async with session_maker.begin() as db:
                await db.execute(text('DELETE FROM pm_mail_log'))
                await db.execute(text('DELETE FROM pm_si_file'))
                await db.execute(text('DELETE FROM pm_si'))
                await db.execute(text('DELETE FROM pm_party'))
                await db.execute(text('DELETE FROM pm_quote_item'))
                await db.execute(text('DELETE FROM pm_quote'))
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
    body = res.json()
    assert body['code'] == 200, body
    return body['data']


def test_create_si_generates_a_number_in_the_card_format(client: TestClient, token_headers: dict[str, str]) -> None:
    """创建即发号，格式 `BKK03-<DC>-DRT-AUT-<NNN>`（主楼不带 MAIN 段）"""
    data = create_si(client, token_headers)
    assert re.fullmatch(r'BKK03-DCS-DRT-AUT-\d{3}', data['si_no']), data['si_no']
    assert data['dc'] == TEST_DC
    assert data['pack'] == 'MAIN'
    assert data['status'] == 'DRAFT'
    assert data['archived'] is False
    assert isinstance(data['id'], str)  # 雪花 ID 字符串（硬纪律 6）


def test_fitout_number_carries_the_fitout_segment(client: TestClient, token_headers: dict[str, str]) -> None:
    data = create_si(client, token_headers, pack='FITOUT')
    assert re.fullmatch(r'BKK03-DCS-FITOUT-DRT-AUT-\d{3}', data['si_no']), data['si_no']


def test_list_and_detail(client: TestClient, token_headers: dict[str, str]) -> None:
    created = create_si(client, token_headers)

    page = client.get(PM_SI, headers=token_headers).json()['data']
    assert page['total'] == 1
    assert page['items'][0]['id'] == created['id']

    detail = client.get(f'{PM_SI}/{created["id"]}', headers=token_headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()['data']['si_no'] == created['si_no']


def test_t4_put_with_si_no_does_not_change_the_number(client: TestClient, token_headers: dict[str, str]) -> None:
    """T4：更新时传 `si_no` 无效 —— 编号不变。

    Update DTO 里没有 `si_no` 字段，pydantic 会静默丢弃请求体里的这个键；即使有人手写
    一个「改编号」的实现，业务表的唯一索引也会在提交时兜底。这里断言的是「接口层面就不收」。
    """
    created = create_si(client, token_headers)
    original = created['si_no']

    res = client.put(
        f'{PM_SI}/{created["id"]}',
        headers=token_headers,
        json={'title': '改标题', 'si_no': 'BKK03-HACKED-DRT-AUT-999'},
    )
    assert res.status_code == 200, res.text
    assert res.json()['code'] == 200

    detail = client.get(f'{PM_SI}/{created["id"]}', headers=token_headers).json()['data']
    assert detail['si_no'] == original, f'编号被改了：{detail["si_no"]!r} != {original!r}'
    assert detail['title'] == '改标题'


def test_update_is_partial(client: TestClient, token_headers: dict[str, str]) -> None:
    created = create_si(client, token_headers)

    res = client.put(f'{PM_SI}/{created["id"]}', headers=token_headers, json={'remark': '补充说明'})
    assert res.status_code == 200, res.text

    detail = client.get(f'{PM_SI}/{created["id"]}', headers=token_headers).json()['data']
    assert detail['remark'] == '补充说明'
    assert detail['title'] == '测试指令单'  # 没传的字段保持原值


def test_issued_no_create_update_read(client: TestClient, token_headers: dict[str, str]) -> None:
    """`issued_no`（发出方编号）创建 / 更新 / 读取回显。"""
    created = create_si(client, token_headers, issued_no='SI-OUT-001')
    assert created['issued_no'] == 'SI-OUT-001'

    res = client.put(f'{PM_SI}/{created["id"]}', headers=token_headers, json={'issued_no': 'SI-OUT-002'})
    assert res.status_code == 200, res.text

    detail = client.get(f'{PM_SI}/{created["id"]}', headers=token_headers).json()['data']
    assert detail['issued_no'] == 'SI-OUT-002'


def test_issued_no_defaults_to_none(client: TestClient, token_headers: dict[str, str]) -> None:
    data = create_si(client, token_headers)
    assert data['issued_no'] is None


def test_detail_aggregates_in_and_out_quotes() -> None:
    """详情聚合：有 IN / OUT 报价单时返回对应单号 + 合计。"""

    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as db:
                si = PmSi(dc=TEST_DC, pack='MAIN', si_no='BKK03-DCS-DRT-AUT-999', title='聚合测试')
                db.add(si)
                await db.flush()

                db.add(
                    PmQuote(
                        direction='IN',
                        dc=TEST_DC,
                        pack='MAIN',
                        quote_no='BKK03-DCS-DRT-QIN-001',
                        si_id=si.id,
                        total_amount=Decimal('100.0000'),
                    )
                )
                db.add(
                    PmQuote(
                        direction='OUT',
                        dc=TEST_DC,
                        pack='MAIN',
                        quote_no='BKK03-DCS-DRT-QTN-001',
                        si_id=si.id,
                        total_amount=Decimal('150.0000'),
                    )
                )
                await db.flush()

                detail = await pm_si_service.get_si(db, si.id)
                assert detail.in_quote_no == 'BKK03-DCS-DRT-QIN-001'
                assert detail.out_quote_no == 'BKK03-DCS-DRT-QTN-001'
                assert detail.in_total_amount == Decimal('100.0000')
                assert detail.out_total_amount == Decimal('150.0000')
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_archive_sets_closed(client: TestClient, token_headers: dict[str, str]) -> None:
    created = create_si(client, token_headers)

    res = client.post(f'{PM_SI}/{created["id"]}/archive', headers=token_headers)
    assert res.status_code == 200, res.text
    data = res.json()['data']
    assert data['archived'] is True
    assert data['status'] == 'CLOSED'


def test_delete_is_logical(client: TestClient, token_headers: dict[str, str]) -> None:
    created = create_si(client, token_headers)

    res = client.request('DELETE', PM_SI, headers=token_headers, json={'pks': [created['id']]})
    assert res.status_code == 200, res.text

    assert client.get(f'{PM_SI}/{created["id"]}', headers=token_headers).status_code == 404
    assert client.get(PM_SI, headers=token_headers).json()['data']['total'] == 0


def test_detail_of_unknown_si_is_404(client: TestClient, token_headers: dict[str, str]) -> None:
    res = client.get(f'{PM_SI}/2049629108299009999', headers=token_headers)
    assert res.status_code == 404, res.text


def test_upload_and_list_files(client: TestClient, token_headers: dict[str, str]) -> None:
    """附件上传走存储（默认内置本地存储），`pm_si_file` 记 file_id + 原始名快照"""
    created = create_si(client, token_headers)

    res = client.post(
        f'{PM_SI}/{created["id"]}/files',
        headers=token_headers,
        files={'file': ('指令正文.pdf', b'%PDF-1.4 test si attachment', 'application/pdf')},
        params={'kind': 'ORDER'},
    )
    assert res.status_code == 200, res.text
    file_data = res.json()['data']
    assert file_data['kind'] == 'ORDER'
    assert file_data['name'] == '指令正文.pdf'
    assert file_data['si_id'] == created['id']

    listing = client.get(f'{PM_SI}/{created["id"]}/files', headers=token_headers)
    assert listing.status_code == 200, listing.text
    rows = listing.json()['data']
    assert len(rows) == 1
    assert rows[0]['file_id'] == file_data['file_id']


def test_overlong_title_is_a_422(client: TestClient, token_headers: dict[str, str]) -> None:
    """`title` 是 `UniversalStr(256)`，超长报 422 且点出字段名（ColumnLengthChecked）"""
    res = client.post(PM_SI, headers=token_headers, json={'dc': TEST_DC, 'pack': 'MAIN', 'title': 'x' * 257})
    assert res.status_code == 422, res.text
    assert 'title' in res.json()['msg'], res.text
