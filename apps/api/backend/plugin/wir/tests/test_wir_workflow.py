"""WIR 审批流（`biz_type='wir'`）：走完到 approved 时调 `wir_done`，以及字段权限。

WIR 台账本身是纯数据表，审批流是**表单式业务审批**（`plugin/wir/handler.py` 的
`WirHandler`）：发起人填表单（名称 / PDF / 位置）→ 直属主管（填 DOC 编号）→
人事备案（填 TML 备号）→ 抄送交接人，`approved` 时 `on_finished` 调 `wir_done`。

这里用 `user` 规则把「直属主管 / 人事备案」固定到测试用户上（不依赖角色 ID 和
部门负责人，那两个是种子 / 迁移里才有的真实语义），专盯三件事：

- 表单式业务审批（biz_type 非 form 但 biz_id 为空）走通，不撞 `active_key` 唯一约束
- `approved` 时 `wir_done` 被调、拿到完整 form_data（含主管 / 人事回填的编号）
- 「可编辑 + 必填」的字段在对应节点没填就不许同意
"""

import asyncio

from collections.abc import Callable, Generator
from typing import Any

import pytest

from sqlalchemy import text
from starlette.testclient import TestClient

from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.workflow.tests.conftest import key, ok

Login = Callable[[str], dict[str, str]]
Uid = Callable[[str], str]

PASSWORD = '123456'


def _purge_workflow() -> None:
    """硬删测试建出来的审批数据（workflow 的 conftest 清不到 wir 测试目录）。"""

    async def run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:
                for table in ('wf_cc', 'wf_action_record', 'wf_task', 'wf_instance'):
                    await s.execute(text(f'DELETE FROM {table}'))
                await s.execute(
                    text(
                        'DELETE FROM wf_definition_version WHERE definition_id IN '
                        "(SELECT id FROM wf_definition WHERE code LIKE 'PYTEST%')"
                    )
                )
                await s.execute(text("DELETE FROM wf_definition WHERE code LIKE 'PYTEST%'"))
        finally:
            await engine.dispose()

    asyncio.run(run())


@pytest.fixture(scope='module', autouse=True)
def _clean_workflow() -> Generator[None, None, None]:
    _purge_workflow()
    yield
    _purge_workflow()


#: 测试用表单 —— f_file 不设 required（附件上传机制另有 test_attachments.py 覆盖）
WIR_FORM = {
    'schemaVersion': 1,
    'fields': [
        {'id': 'f_name', 'type': 'text', 'label': 'WIR 名称', 'required': True},
        {'id': 'f_file', 'type': 'attachment', 'label': 'PDF 文件'},
        {'id': 'f_location', 'type': 'text', 'label': 'WIR 位置', 'required': True},
        {'id': 'f_handover', 'type': 'user', 'label': '交接人'},
        {'id': 'f_doc_no', 'type': 'text', 'label': 'WIR DOC 编号', 'required': True, 'placeholder': '主管审批时填写'},
        {'id': 'f_tml_no', 'type': 'text', 'label': 'TML 备号', 'required': True, 'placeholder': '人事备案时填写'},
    ],
}


def _model(supervisor: str, hr: str) -> dict:
    """直属主管（填 f_doc_no）→ 人事备案（填 f_tml_no）→ 抄送交接人（表单选的 f_handover）"""
    return {
        'schemaVersion': 1,
        'root': {
            'type': 'start',
            'id': 'start',
            'fieldPerms': {'f_doc_no': 'hidden', 'f_tml_no': 'hidden'},
            'next': {
                'type': 'approval',
                'id': 'n_leader',
                'name': '直属主管',
                'mode': 'any',
                'assignee': {'kind': 'user', 'user_ids': [supervisor]},
                'onEmpty': 'reject',
                'fieldPerms': {'f_doc_no': 'editable', 'f_tml_no': 'hidden'},
                'next': {
                    'type': 'approval',
                    'id': 'n_hr',
                    'name': '人事备案',
                    'mode': 'any',
                    'assignee': {'kind': 'user', 'user_ids': [hr]},
                    'onEmpty': 'reject',
                    'fieldPerms': {'f_doc_no': 'readonly', 'f_tml_no': 'editable'},
                    'next': {
                        'type': 'cc',
                        'id': 'cc_handover',
                        'name': '抄送交接人',
                        'targets': [{'kind': 'var_user', 'field': 'f_handover'}],
                        'next': None,
                    },
                },
            },
        },
    }


@pytest.fixture(scope='module')
def login(client: TestClient) -> Login:
    cache: dict[str, dict[str, str]] = {}

    def _login(username: str) -> dict[str, str]:
        if username not in cache:
            resp = client.post('/auth/login/swagger', params={'username': username, 'password': PASSWORD})
            assert resp.status_code == 200, resp.text
            body = resp.json()
            cache[username] = {'Authorization': f'{body["token_type"]} {body["access_token"]}'}
        return cache[username]

    return _login


@pytest.fixture(scope='module')
def uid(client: TestClient, token_headers: dict[str, str]) -> Uid:
    cache: dict[str, str] = {}

    def _uid(username: str) -> str:
        if username not in cache:
            data = client.get('/sys/users', headers=token_headers, params={'username': username}).json()['data']
            hits = [u for u in data['items'] if u['username'] == username]
            assert len(hits) == 1, f'找不到用户 {username}'
            cache[username] = str(hits[0]['id'])
        return cache[username]

    return _uid


def _publish_wir(client: TestClient, admin: dict[str, str], code: str, supervisor: str, hr: str) -> None:
    pk = ok(
        client.post(
            '/sys/workflow/definitions',
            headers=admin,
            json={'code': code, 'name': code, 'biz_type': 'form', 'form': WIR_FORM, 'model': _model(supervisor, hr)},
        )
    )['id']
    res = ok(client.post(f'/sys/workflow/definitions/{pk}/publish', headers=admin))
    assert res['published'], res


def test_wir_flow_runs_to_approved_and_calls_wir_done(
    client: TestClient,
    token_headers: dict[str, str],
    login: Login,
    uid: Uid,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """走完 → approved，`wir_done` 被调且拿到含回填编号的完整 form_data。"""
    from backend.plugin.workflow import handler as wf_handler

    calls: list[dict[str, Any]] = []

    async def _fake_done(event: Any) -> None:  # ruff: ignore[unused-async] —— 结束钩子被 await 调用
        calls.append(event.form_data)

    # 结束钩子按流程 code 注册；测试流程 code 是 PYTEST_WIR_FLOW，直接挂到钩子表上
    monkeypatch.setitem(wf_handler._FINISH_HOOKS, 'PYTEST_WIR_FLOW', _fake_done)

    supervisor, hr = uid('zhaolei'), uid('zhoumin')
    _publish_wir(client, token_headers, 'PYTEST_WIR_FLOW', supervisor, hr)

    pk = ok(
        client.post(
            '/sys/workflow/instances',
            headers=login('sunqiang'),
            json={
                'code': 'PYTEST_WIR_FLOW',
                'form': {'f_name': '线槽安装检查', 'f_location': 'DC1-Fitout', 'f_handover': uid('wangfang')},
                'key': key(),
            },
        )
    )['instance_id']

    # 主管填 WIR DOC 编号同意
    ok(
        client.post(
            f'/sys/workflow/instances/{pk}/actions',
            headers=login('zhaolei'),
            json={'action': 'approve', 'key': key(), 'form': {'f_doc_no': 'DOC-2026-001'}},
        )
    )
    # 人事填 TML 备号同意 → 走到抄送节点后实例结束
    ok(
        client.post(
            f'/sys/workflow/instances/{pk}/actions',
            headers=login('zhoumin'),
            json={'action': 'approve', 'key': key(), 'form': {'f_tml_no': 'TML-2026-001'}},
        )
    )

    assert len(calls) == 1, f'wir_done 应被调用一次，实际 {len(calls)} 次'
    assert calls[0]['f_doc_no'] == 'DOC-2026-001'
    assert calls[0]['f_tml_no'] == 'TML-2026-001'
    assert calls[0]['f_name'] == '线槽安装检查'

    detail = ok(client.get(f'/sys/workflow/instances/{pk}', headers=login('sunqiang')))
    assert detail['instance']['status'] == 'approved'


def test_wir_supervisor_must_fill_doc_no(
    client: TestClient, token_headers: dict[str, str], login: Login, uid: Uid
) -> None:
    """主管节点 `f_doc_no` 可编辑 + 必填：不填就同意被拒。"""
    supervisor, hr = uid('zhaolei'), uid('zhoumin')
    _publish_wir(client, token_headers, 'PYTEST_WIR_DOC', supervisor, hr)
    pk = ok(
        client.post(
            '/sys/workflow/instances',
            headers=login('sunqiang'),
            json={'code': 'PYTEST_WIR_DOC', 'form': {'f_name': 'x', 'f_location': 'y'}, 'key': key()},
        )
    )['instance_id']

    resp = client.post(
        f'/sys/workflow/instances/{pk}/actions',
        headers=login('zhaolei'),
        json={'action': 'approve', 'key': key()},
    )
    assert resp.status_code != 200, resp.text


def test_wir_hr_must_fill_tml_no(client: TestClient, token_headers: dict[str, str], login: Login, uid: Uid) -> None:
    """人事节点 `f_tml_no` 可编辑 + 必填：主管过了之后，人事不填 TML 就同意被拒。"""
    supervisor, hr = uid('zhaolei'), uid('zhoumin')
    _publish_wir(client, token_headers, 'PYTEST_WIR_TML', supervisor, hr)
    pk = ok(
        client.post(
            '/sys/workflow/instances',
            headers=login('sunqiang'),
            json={'code': 'PYTEST_WIR_TML', 'form': {'f_name': 'x', 'f_location': 'y'}, 'key': key()},
        )
    )['instance_id']

    # 主管先填 DOC 通过，单子到人事
    ok(
        client.post(
            f'/sys/workflow/instances/{pk}/actions',
            headers=login('zhaolei'),
            json={'action': 'approve', 'key': key(), 'form': {'f_doc_no': 'DOC-1'}},
        )
    )
    # 人事不填 TML 就同意 → 被拒
    resp = client.post(
        f'/sys/workflow/instances/{pk}/actions',
        headers=login('zhoumin'),
        json={'action': 'approve', 'key': key()},
    )
    assert resp.status_code != 200, resp.text
