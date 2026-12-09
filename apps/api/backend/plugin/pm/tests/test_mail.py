"""M3 · 邮件（T11）：发信成功写 OK、失败写 FAIL + error，**不抛 500**。

- mock 的是 `backend.plugin.pm.service.mail_service.send_email`（SI 发信真正调的那个引用），
  不连真实 SMTP —— 这条测的是「失败不能让接口 500」这件事本身，不是 SMTP。
- 成功 / 失败都要写 `pm_mail_log`，且 `biz_no` 记 SI 编号、`to_addrs` 记收件人。
"""

from __future__ import annotations

import asyncio

from typing import TYPE_CHECKING

import pytest

from sqlalchemy import text

from backend.common.exception import errors
from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url

if TYPE_CHECKING:
    from collections.abc import Iterator

    from starlette.testclient import TestClient

PM_SI = '/sys/pm/si'
TEST_DC = 'DCM'


def purge() -> None:
    async def _run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        session_maker = create_database_async_session(engine)
        try:
            async with session_maker.begin() as db:
                await db.execute(text('DELETE FROM pm_mail_log'))
                await db.execute(text('DELETE FROM pm_si_file'))
                await db.execute(text('DELETE FROM pm_si'))
                await db.execute(text(f"DELETE FROM pm_doc_seq WHERE dc = '{TEST_DC}'"))
        finally:
            await engine.dispose()

    asyncio.run(_run())


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    purge()
    yield
    purge()


def fetch_rows(sql: str, **params: object) -> list[dict[str, object]]:
    async def _run() -> list[dict[str, object]]:
        engine = create_database_async_engine(get_database_url(unittest=True))
        session_maker = create_database_async_session(engine)
        try:
            async with session_maker.begin() as session:
                result = await session.execute(text(sql), params)
                return [dict(row._mapping) for row in result]
        finally:
            await engine.dispose()

    return asyncio.run(_run())


def create_si(client: TestClient, headers: dict[str, str]) -> dict:
    res = client.post(PM_SI, headers=headers, json={'dc': TEST_DC, 'pack': 'MAIN', 'title': '邮件测试指令单'})
    assert res.status_code == 200, res.text
    return res.json()['data']


async def _boom(*args, **kwargs):
    await asyncio.sleep(0)
    raise errors.GatewayError(msg='邮件发送失败，请稍后重试或联系管理员')


async def _ok(*args, **kwargs):
    await asyncio.sleep(0)
    return


def test_t11_send_failure_returns_200_and_logs_fail(
    client: TestClient, token_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """SMTP 失败 → confirm 接口正常返回（非 500），pm_mail_log 记 FAIL + 错误"""
    import backend.plugin.pm.service.mail_service as mail_mod

    si = create_si(client, token_headers)
    monkeypatch.setattr(mail_mod, 'send_email', _boom)

    res = client.post(f'{PM_SI}/{si["id"]}/confirm', headers=token_headers, json={'to_addrs': ['a@example.com']})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body['code'] == 200, body
    # 确认动作本身照常生效（确认后发出），邮件失败不阻断
    assert body['data']['status'] == 'ISSUED'
    assert body['data']['confirmed_by']

    rows = fetch_rows('SELECT * FROM pm_mail_log WHERE biz_id = :pk ORDER BY id', pk=int(si['id']))
    assert len(rows) == 1, rows
    assert rows[0]['result'] == 'FAIL'
    assert '邮件发送失败' in str(rows[0]['error'])
    assert rows[0]['biz_no'] == si['si_no']
    assert rows[0]['to_addrs'] == 'a@example.com'


def test_t11_send_success_logs_ok(
    client: TestClient, token_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """发信成功 → pm_mail_log 记 OK，无 error"""
    import backend.plugin.pm.service.mail_service as mail_mod

    si = create_si(client, token_headers)
    monkeypatch.setattr(mail_mod, 'send_email', _ok)

    res = client.post(f'{PM_SI}/{si["id"]}/send', headers=token_headers, json={'to_addrs': ['b@example.com']})
    assert res.status_code == 200, res.text
    assert res.json()['data']['sent_at'] is not None

    rows = fetch_rows('SELECT * FROM pm_mail_log WHERE biz_id = :pk ORDER BY id', pk=int(si['id']))
    assert len(rows) == 1, rows
    assert rows[0]['result'] == 'OK'
    assert rows[0]['error'] is None


def test_send_without_recipients_is_a_400(client: TestClient, token_headers: dict[str, str]) -> None:
    """没有收件人（请求没传 + 往来单位空）→ 400，不写 mail log，不 500"""
    si = create_si(client, token_headers)

    res = client.post(f'{PM_SI}/{si["id"]}/send', headers=token_headers, json={})
    assert res.status_code == 400, res.text

    rows = fetch_rows('SELECT count(*) AS n FROM pm_mail_log WHERE biz_id = :pk', pk=int(si['id']))
    assert rows[0]['n'] == 0


def test_test_mail_without_password_is_a_clear_400(client: TestClient, token_headers: dict[str, str]) -> None:
    """密码未配置（EMAIL_PASSWORD 空）→ /mails/test 明确 400「未配置密码」，不 500、不静默成功、不写 log"""
    res = client.post('/sys/pm/mails/test?to_addrs=a@example.com', headers=token_headers)
    assert res.status_code == 400, res.text
    assert ('EMAIL_PASSWORD' in res.text) or ('未配置' in res.text), res.text

    rows = fetch_rows('SELECT count(*) AS n FROM pm_mail_log')
    assert rows[0]['n'] == 0
