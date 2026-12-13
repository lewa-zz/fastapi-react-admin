"""WIR 业务流程（业务审批，biz_type='wir_record'）端到端测试。

流程（种子里的「WIR 业务流程」，code='WIR'）：
    台账发起（上传待审核 PDF，记 `drt_submitted`）
    → PMX 审核（`PMXWIR_001` 角色，填 PMWeb 编号 + 改后 PDF）
    → CB 审核（`CB` 角色，填 TML 编号 + 签名 PDF + 批复状态）

结束回调 `WirHandler.on_finished` 把编号 / 日期 / 批复状态写回台账。

测试库由 `reset_test_db` 灌种子：流程定义、PMXWIR_001 / CB 角色、wir 菜单和授权
（含 `wir:record:start`、`sys:file:upload`）都在。这里只补「谁当审核人」：
给 zhoumin 绑 PMXWIR_001、wangfang 绑 CB（sunqiang 是 STAFF，当发起人）。
"""

import asyncio

from collections.abc import Callable, Generator

import pytest

from sqlalchemy import text
from starlette.testclient import TestClient

from backend.core.conf import settings
from backend.database.db import create_database_async_engine, create_database_async_session, get_database_url
from backend.plugin.workflow.tests.conftest import key, ok

Login = Callable[[str], dict[str, str]]

PASSWORD = '123456'

#: 测试建的台账记录带这个标记，清理时只删自己的
_MARK = 'PYTEST 业务流程'


def _purge() -> None:
    """硬删测试建出来的数据：审批实例 + 测试台账记录 + 审核人角色绑定。"""

    async def run() -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:
                for table in ('wf_ai_assist', 'wf_ai_review', 'wf_cc', 'wf_action_record', 'wf_task', 'wf_instance'):
                    await s.execute(text(f'DELETE FROM {table}'))
                await s.execute(text('DELETE FROM wir_record WHERE description LIKE :m'), {'m': f'{_MARK}%'})
                await s.execute(
                    text(
                        'DELETE FROM sys_user_role WHERE role_id IN '
                        "(SELECT id FROM sys_role WHERE code IN ('PMXWIR_001', 'CB'))"
                    )
                )
        finally:
            await engine.dispose()

    asyncio.run(run())


def _bind_reviewers() -> None:
    """zhoumin → PMXWIR_001（PMX 审核人）、wangfang → CB（CB 审核人）。"""

    async def run() -> None:
        import redis.asyncio as aioredis

        # 独立 redis 连接：全局 redis_client 挂在 TestClient 的事件循环上，这里 asyncio.run 是新循环
        cache = aioredis.from_url(
            f'redis://{settings.REDIS_HOST}:{settings.REDIS_PORT}/{settings.REDIS_DATABASE}',
            password=settings.REDIS_PASSWORD or None,
        )
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:
                rows = (
                    await s.execute(
                        text(
                            'SELECT r.code AS role, u.id AS uid FROM sys_user u '
                            'JOIN sys_user_role ur ON ur.user_id = u.id '
                            'JOIN sys_role r ON r.id = ur.role_id '
                            "WHERE u.username IN ('zhoumin', 'wangfang') AND r.code IN ('PMXWIR_001', 'CB')"
                        )
                    )
                ).all()
                pairs = {(r[0], r[1]) for r in rows}
                for seq, (role, uid, rid) in enumerate(
                    (
                        (
                            'PMXWIR_001',
                            (await s.execute(text("SELECT id FROM sys_user WHERE username='zhoumin'"))).scalar(),
                            (await s.execute(text("SELECT id FROM sys_role WHERE code='PMXWIR_001'"))).scalar(),
                        ),
                        (
                            'CB',
                            (await s.execute(text("SELECT id FROM sys_user WHERE username='wangfang'"))).scalar(),
                            (await s.execute(text("SELECT id FROM sys_role WHERE code='CB'"))).scalar(),
                        ),
                    ),
                    start=1,
                ):
                    if (role, uid) in pairs:
                        continue
                    await s.execute(
                        text('INSERT INTO sys_user_role (id, user_id, role_id) VALUES (:i, :u, :r)'),
                        {'i': 4000000000000000601 + seq, 'u': uid, 'r': rid},
                    )
                    # 权限快照缓存在 Redis（fba:user:<id>），直接改库不经过服务层不会自动清 ——
                    # 不清的话旧快照里没有新角色的权限，RBAC 拿旧权限判 403
                    await cache.delete(f'{settings.JWT_USER_REDIS_PREFIX}:{uid}')
        finally:
            await engine.dispose()
            await cache.aclose()

    asyncio.run(run())


@pytest.fixture(scope='module', autouse=True)
def _clean() -> Generator[None, None, None]:
    _purge()
    _bind_reviewers()
    yield
    _purge()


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


def _create_record(client: TestClient, headers: dict[str, str], description: str | None = None) -> str:
    data = ok(
        client.post(
            '/sys/wir',
            headers=headers,
            json={'from_party': 'DRT', 'description': description or _MARK, 'dc': 'DC1-Fitout'},
        )
    )
    assert data['doc_status'] == 'Pending Review', data
    return str(data['id'])


def _pdf() -> tuple[str, bytes, str]:
    return ('review.pdf', b'%PDF-1.4 PYTEST', 'application/pdf')


def _start_flow(client: TestClient, headers: dict[str, str], pk: str) -> str:
    name, content, mime = _pdf()
    data = ok(client.post(f'/sys/wir/{pk}/start-flow', headers=headers, files={'file': (name, content, mime)}))
    return str(data['instance_id'])


def _upload_file(client: TestClient, headers: dict[str, str], name: str = 'doc.pdf') -> str:
    data = ok(
        client.post('/sys/files/upload', headers=headers, files={'file': (name, b'%PDF-1.4 PYTEST', 'application/pdf')})
    )
    return str(data['id'])


def _file_path(file_id: str) -> str:
    """`sys_file.path` —— 相对落盘根目录的路径（台账 `filepath` 列要存的就是它）。"""

    async def run() -> str:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:
                value = await s.scalar(text('SELECT path FROM sys_file WHERE id = :i'), {'i': int(file_id)})
                assert value, f'sys_file {file_id} 没有 path'
                return str(value)
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_doc_status_defaults_to_pending_review(client: TestClient, login: Login) -> None:
    """新建台账记录不传批复状态 → 默认 Pending Review，且库里非空。"""
    headers = login('sunqiang')
    pk = _create_record(client, headers, f'{_MARK} default')
    detail = ok(client.get(f'/sys/wir/{pk}', headers=headers))
    assert detail['doc_status'] == 'Pending Review'


def test_stats_count_total_settled_and_in_flow(client: TestClient, login: Login) -> None:
    """统计：总数 / 已批复 / 审批中三个口径。"""
    headers = login('sunqiang')

    p1 = _create_record(client, headers, f'{_MARK} stats pending')
    p2 = _create_record(client, headers, f'{_MARK} stats settled')

    async def _set(pk: str) -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:
                await s.execute(text("UPDATE wir_record SET doc_status='approved' WHERE id=:pk"), {'pk': int(pk)})
        finally:
            await engine.dispose()

    asyncio.run(_set(p2))
    stats = ok(client.get('/sys/wir/stats', headers=headers))
    assert stats['total'] >= 2, stats
    assert stats['approved'] >= 1, stats
    assert stats['in_flow'] == 0, stats

    _start_flow(client, headers, p1)
    stats = ok(client.get('/sys/wir/stats', headers=headers))
    assert stats['in_flow'] == 1, stats


def test_start_flow_guards_settled_and_running(client: TestClient, login: Login) -> None:
    """已批复的记录不能再发起；在途的记录不能重复发起。"""
    headers = login('sunqiang')
    p1 = _create_record(client, headers, f'{_MARK} guards')
    _start_flow(client, headers, p1)
    # 在途：重复发起被拒
    resp = client.post(f'/sys/wir/{p1}/start-flow', headers=headers, files={'file': _pdf()})
    assert resp.status_code == 409, resp.text

    # 已批复：直接改库成 approved 后再发起被拒
    async def _settle(pk: str) -> None:
        engine = create_database_async_engine(get_database_url(unittest=True))
        maker = create_database_async_session(engine)
        try:
            async with maker.begin() as s:
                await s.execute(text("UPDATE wir_record SET doc_status='approved' WHERE id=:pk"), {'pk': int(pk)})
        finally:
            await engine.dispose()

    p2 = _create_record(client, headers, f'{_MARK} guards settled')
    asyncio.run(_settle(p2))
    resp = client.post(f'/sys/wir/{p2}/start-flow', headers=headers, files={'file': _pdf()})
    assert resp.status_code == 409, resp.text


def test_flow_runs_to_approved_and_writes_back(client: TestClient, login: Login) -> None:
    """全链路：发起 → PMX 填编号同意 → CB 填 TML + 批复状态同意 → 台账回写。"""
    pk = _create_record(client, login('sunqiang'), f'{_MARK} full')
    instance_id = _start_flow(client, login('sunqiang'), pk)

    # 发起后 drt_submitted 已记，批复状态切到 Running（流转中）
    detail = ok(client.get(f'/sys/wir/{pk}', headers=login('sunqiang')))
    assert detail['drt_submitted'] is not None
    assert detail['doc_status'] == 'Running', detail

    # PMX（zhoumin）填 PMWeb 编号 + 改后 PDF，同意
    pmx_pdf = _upload_file(client, login('zhoumin'), 'pmx.pdf')
    ok(
        client.post(
            f'/sys/workflow/instances/{instance_id}/actions',
            headers=login('zhoumin'),
            json={'action': 'approve', 'key': key(), 'form': {'f_pmweb_no': 'PMWEB-2026-001', 'f_pmx_pdf': [pmx_pdf]}},
        )
    )

    # 逐步回写：PMX 一步办完，PMWeb 编号 + PMX 提交日期立刻进台账（不用等流程结束）
    detail = ok(client.get(f'/sys/wir/{pk}', headers=login('sunqiang')))
    assert detail['pmweb_no'] == 'PMWEB-2026-001', detail
    assert detail['pmx_submitted'] is not None, detail
    assert detail['doc_status'] == 'Running', detail

    # CB（wangfang）填 TML 编号 + 签名 PDF + 批复状态，同意 → 流程结束
    cb_pdf = _upload_file(client, login('wangfang'), 'cb.pdf')
    ok(
        client.post(
            f'/sys/workflow/instances/{instance_id}/actions',
            headers=login('wangfang'),
            json={
                'action': 'approve',
                'key': key(),
                'form': {'f_tml_no': 'TML-2026-001', 'f_cb_pdf': [cb_pdf], 'f_doc_status': 'approved'},
            },
        )
    )

    # 台账回写：编号 / 日期 / 批复状态
    detail = ok(client.get(f'/sys/wir/{pk}', headers=login('sunqiang')))
    assert detail['doc_status'] == 'approved', detail
    assert detail['pmweb_no'] == 'PMWEB-2026-001', detail
    assert detail['tml_no'] == 'TML-2026-001', detail
    assert detail['drt_submitted'] is not None
    assert detail['pmx_submitted'] is not None
    assert detail['cb_inspection'] is not None
    # 签字件：台账里存的是 CB 那份 PDF 的落盘路径（sys_file.path），不是文件 ID / 原名
    assert detail['filepath'] == _file_path(cb_pdf), detail

    # 审批详情的摘要带着台账业务信息（发起时只填了 DC / 提交方，PMWeb / TML 是后面填的 ——
    # 每办完一步刷新一次，所以流程结束时两个编号都在）
    inst = ok(client.get(f'/sys/workflow/instances/{instance_id}', headers=login('sunqiang')))
    summary = inst['instance']['summary']
    assert 'PMWeb: PMWEB-2026-001' in summary, summary
    assert 'TML: TML-2026-001' in summary, summary
    assert 'DC: DC1-Fitout' in summary, summary
    assert '提交方: DRT' in summary, summary


def test_snapshot_summary_carries_ledger_business_fields(client: TestClient, login: Login) -> None:
    """发起时写入实例摘要的就是台账业务信息：有值才拼、空的不拼；标题仍是检查内容。"""
    headers = login('sunqiang')
    description = f'{_MARK} summary'
    data = ok(
        client.post(
            '/sys/wir',
            headers=headers,
            json={
                'from_party': 'DRT',
                'description': description,
                'dc': 'DC2-Fitout',
                'discipline': 'BMS',
                'doc_type': 'MIR',
                # tml_no / pmweb_no 发起时还没有（PMX / CB 之后才填）→ 摘要里不该出现
            },
        )
    )
    pk = str(data['id'])
    instance_id = _start_flow(client, headers, pk)

    inst = ok(client.get(f'/sys/workflow/instances/{instance_id}', headers=headers))
    summary = inst['instance']['summary']
    assert '专业: BMS' in summary, summary
    assert 'DC: DC2-Fitout' in summary, summary
    assert '提交方: DRT' in summary, summary
    assert '类型: MIR' in summary, summary
    assert 'TML' not in summary, summary
    assert 'PMWeb' not in summary, summary
    # 标题保持原口径：检查内容优先
    assert inst['instance']['title'] == description, inst['instance']['title']


def test_filepath_joins_every_cb_pdf_path(client: TestClient, login: Login) -> None:
    """CB 挂了两份签名 PDF → 台账 `filepath` 是两个落盘路径用 `、` 拼起来。"""
    pk = _create_record(client, login('sunqiang'), f'{_MARK} multi pdf')
    instance_id = _start_flow(client, login('sunqiang'), pk)

    pmx_pdf = _upload_file(client, login('zhoumin'), 'pmx.pdf')
    ok(
        client.post(
            f'/sys/workflow/instances/{instance_id}/actions',
            headers=login('zhoumin'),
            json={'action': 'approve', 'key': key(), 'form': {'f_pmweb_no': 'PMWEB-MULTI', 'f_pmx_pdf': [pmx_pdf]}},
        )
    )

    cb_pdf_a = _upload_file(client, login('wangfang'), 'cb-a.pdf')
    cb_pdf_b = _upload_file(client, login('wangfang'), 'cb-b.pdf')
    ok(
        client.post(
            f'/sys/workflow/instances/{instance_id}/actions',
            headers=login('wangfang'),
            json={
                'action': 'approve',
                'key': key(),
                'form': {'f_tml_no': 'TML-MULTI', 'f_cb_pdf': [cb_pdf_a, cb_pdf_b], 'f_doc_status': 'approved'},
            },
        )
    )

    detail = ok(client.get(f'/sys/wir/{pk}', headers=login('sunqiang')))
    expected = f'{_file_path(cb_pdf_a)}、{_file_path(cb_pdf_b)}'
    assert detail['filepath'] == expected, detail


def test_cb_must_fill_tml_and_status(client: TestClient, login: Login) -> None:
    """CB 节点 TML 编号 / 批复状态「可编辑 + 必填」：不填就同意被拒。"""
    pk = _create_record(client, login('sunqiang'), f'{_MARK} cb required')
    instance_id = _start_flow(client, login('sunqiang'), pk)

    pmx_pdf = _upload_file(client, login('zhoumin'), 'pmx.pdf')
    ok(
        client.post(
            f'/sys/workflow/instances/{instance_id}/actions',
            headers=login('zhoumin'),
            json={'action': 'approve', 'key': key(), 'form': {'f_pmweb_no': 'PMWEB-X', 'f_pmx_pdf': [pmx_pdf]}},
        )
    )
    resp = client.post(
        f'/sys/workflow/instances/{instance_id}/actions',
        headers=login('wangfang'),
        json={'action': 'approve', 'key': key()},
    )
    assert resp.status_code != 200, resp.text


def test_attachment_fields_stay_visible_at_every_step(client: TestClient, login: Login) -> None:
    """附件字段在「非填写节点」是 readonly 而不是 hidden —— 发起人 + 各级审核人都能看 / 下载各级 PDF。

    期望（`n_pmx` = PMX 审核节点、`n_cb` = CB 审核节点）：

    | 字段 | start | n_pmx | n_cb |
    |---|---|---|---|
    | f_doc_pdf  | editable | readonly | readonly |
    | f_pmx_pdf  | readonly | editable | readonly |
    | f_cb_pdf   | readonly | readonly | editable |

    判据分两层：**可见**看 `form_schema`（hidden 的字段被服务端从 schema 里删掉，不做成前端隐藏）；
    **可改**看 `field_perms`（只有当前有待办的人才有这个字典，没待办时是空的）。
    """
    pk = _create_record(client, login('sunqiang'), f'{_MARK} perms')
    instance_id = _start_flow(client, login('sunqiang'), pk)

    # 发起人：他那一步已经办完（没有待办 → field_perms 为空），所以看 schema 里还在不在
    detail = ok(client.get(f'/sys/workflow/instances/{instance_id}', headers=login('sunqiang')))
    visible = {f['id'] for f in detail['form_schema']['fields']}
    assert {'f_doc_pdf', 'f_pmx_pdf', 'f_cb_pdf'} <= visible, visible
    start_perms = detail['model']['root']['fieldPerms']
    assert start_perms['f_doc_pdf'] == 'editable', start_perms
    assert start_perms['f_pmx_pdf'] == 'readonly', start_perms
    assert start_perms['f_cb_pdf'] == 'readonly', start_perms

    # PMX（zhoumin）：自己那份可填，CB 那份可见不可改（发起人那份也只能看）
    pmx = ok(client.get(f'/sys/workflow/instances/{instance_id}', headers=login('zhoumin')))
    assert {'f_doc_pdf', 'f_pmx_pdf', 'f_cb_pdf'} <= {f['id'] for f in pmx['form_schema']['fields']}
    assert pmx['field_perms']['f_pmx_pdf'] == 'editable', pmx['field_perms']
    assert pmx['field_perms']['f_doc_pdf'] == 'readonly', pmx['field_perms']
    assert pmx['field_perms']['f_cb_pdf'] == 'readonly', pmx['field_perms']

    pmx_pdf = _upload_file(client, login('zhoumin'), 'pmx.pdf')
    ok(
        client.post(
            f'/sys/workflow/instances/{instance_id}/actions',
            headers=login('zhoumin'),
            json={'action': 'approve', 'key': key(), 'form': {'f_pmweb_no': 'PMWEB-PERM', 'f_pmx_pdf': [pmx_pdf]}},
        )
    )

    # CB（wangfang）：自己那份可填，前两级上传的 PDF 都还看得见
    cb = ok(client.get(f'/sys/workflow/instances/{instance_id}', headers=login('wangfang')))
    assert {'f_doc_pdf', 'f_pmx_pdf', 'f_cb_pdf'} <= {f['id'] for f in cb['form_schema']['fields']}
    assert cb['field_perms']['f_cb_pdf'] == 'editable', cb['field_perms']
    assert cb['field_perms']['f_doc_pdf'] == 'readonly', cb['field_perms']
    assert cb['field_perms']['f_pmx_pdf'] == 'readonly', cb['field_perms']


def test_reject_keeps_pending_and_allows_restart(client: TestClient, login: Login) -> None:
    """驳回：doc_status 保持 Pending Review、意见进 comment，可重新发起。"""
    pk = _create_record(client, login('sunqiang'), f'{_MARK} reject')
    instance_id = _start_flow(client, login('sunqiang'), pk)

    ok(
        client.post(
            f'/sys/workflow/instances/{instance_id}/actions',
            headers=login('zhoumin'),
            json={'action': 'reject', 'key': key(), 'opinion': 'PDF 内容不完整，请修改后重新提交'},
        )
    )
    detail = ok(client.get(f'/sys/wir/{pk}', headers=login('sunqiang')))
    assert detail['doc_status'] == 'Pending Review', detail
    assert detail['comment'] == 'PDF 内容不完整，请修改后重新提交', detail

    # 可以重新发起（新实例 seq=2）
    instance_id2 = _start_flow(client, login('sunqiang'), pk)
    assert instance_id2 != instance_id


# ── 最新一轮审批实例透出（列表 + 详情）─────────────────────────────────────────────
# 台账行和审批实例是**多态引用**（`wf_instance.biz_type='wir_record'` + `biz_id=wir_record.id`，
# 没有外键）。一张台账可以驳回重提多轮，所以透出的必须是 `seq` 最大的那一轮 ——
# 否则驳回后重提的台账在列表里还显示「已驳回」，前端状态整页都是旧的。

#: 列表行 / 详情里透出的流程字段（没有流程的行这 5 个键都在、值全为 None）
_FLOW_FIELDS = (
    'flow_instance_id',
    'flow_status',
    'flow_seq',
    'flow_current_node_id',
    'flow_finished_time',
)


def _find_list_row(client: TestClient, headers: dict[str, str], pk: str, description: str) -> dict:
    """按描述过滤列表（默认 size=20 + 按 id 升序，测试库里翻不到自己那行），取出 pk 那一行。"""
    page = ok(client.get('/sys/wir', headers=headers, params={'search': description}))
    rows = {str(item['id']): item for item in page['items']}
    assert pk in rows, f'列表里没有 {pk}（total={page["total"]}, items={sorted(rows)}）'
    return rows[pk]


def _reject(client: TestClient, headers: dict[str, str], instance_id: str, opinion: str) -> None:
    """PMX 节点驳回（驳回即结束本轮实例，台账保持 Pending Review 可重提）。"""
    ok(
        client.post(
            f'/sys/workflow/instances/{instance_id}/actions',
            headers=headers,
            json={'action': 'reject', 'key': key(), 'opinion': opinion},
        )
    )


def test_list_and_detail_report_no_flow_as_null(client: TestClient, login: Login) -> None:
    """没走过审批的台账：列表行和详情里五个 flow_* 字段都在、值全是 null。

    判据是「键在、值为 None」而不是「字段不存在」—— 前端拿 `flow_status ?? '—'` 渲染，
    字段缺失时 TS 类型对不上、运行时却是 undefined；缺键也是一种静默的漂移。
    """
    headers = login('sunqiang')
    description = f'{_MARK} no flow'
    pk = _create_record(client, headers, description)

    row = _find_list_row(client, headers, pk, description)
    for field in _FLOW_FIELDS:
        assert field in row, f'列表行缺字段 {field}：{sorted(row)}'
        assert row[field] is None, row

    detail = ok(client.get(f'/sys/wir/{pk}', headers=headers))
    for field in _FLOW_FIELDS:
        assert field in detail, f'详情缺字段 {field}：{sorted(detail)}'
        assert detail[field] is None, detail


def test_running_flow_exposes_instance_status_and_current_node(client: TestClient, login: Login) -> None:
    """在途实例：flow_instance_id / running / seq=1 / 当前节点有值、结束时间为 null。"""
    headers = login('sunqiang')
    description = f'{_MARK} running flow'
    pk = _create_record(client, headers, description)
    instance_id = _start_flow(client, headers, pk)

    row = _find_list_row(client, headers, pk, description)
    assert str(row['flow_instance_id']) == instance_id, row
    assert row['flow_status'] == 'running', row
    assert row['flow_seq'] == 1, row
    # 发起后停在 PMX 审核节点上 —— 「当前节点」只有运行中才该有值
    assert row['flow_current_node_id'], row
    assert row['flow_finished_time'] is None, row

    detail = ok(client.get(f'/sys/wir/{pk}', headers=headers))
    assert str(detail['flow_instance_id']) == instance_id, detail
    assert detail['flow_status'] == 'running', detail
    assert detail['flow_seq'] == 1, detail
    assert detail['flow_current_node_id'] == row['flow_current_node_id'], detail
    assert detail['flow_finished_time'] is None, detail


def test_latest_round_wins_after_two_rejections(client: TestClient, login: Login) -> None:
    """驳回 → 重提 → 再驳回 → 再重提 → 批完：透出的永远是 seq 最大的那一轮。

    三轮实例的状态分别是 rejected(1) / rejected(2) / approved(3)，且只有第 3 轮有结束时间。
    断言分两次做：第 2 轮驳回后（此时正确答案是「第 2 轮 rejected」，取错成第 1 轮也是
    rejected、光看状态分辨不出来，所以同时钉住 instance_id 和 seq），和第 3 轮批准后。
    """
    headers = login('sunqiang')
    description = f'{_MARK} rounds'
    pk = _create_record(client, headers, description)

    first = _start_flow(client, headers, pk)
    _reject(client, login('zhoumin'), first, '第 1 轮驳回：PDF 缺页')

    second = _start_flow(client, headers, pk)
    _reject(client, login('zhoumin'), second, '第 2 轮驳回：签字不完整')

    # 中间态：第 2 轮驳回后 —— 透出的必须是第 2 轮，不是第 1 轮
    row = _find_list_row(client, headers, pk, description)
    assert row['flow_seq'] == 2, row
    assert row['flow_status'] == 'rejected', row
    assert str(row['flow_instance_id']) == second, row

    # 第 3 轮：走完到 approved
    third = _start_flow(client, headers, pk)
    pmx_pdf = _upload_file(client, login('zhoumin'), 'pmx.pdf')
    ok(
        client.post(
            f'/sys/workflow/instances/{third}/actions',
            headers=login('zhoumin'),
            json={'action': 'approve', 'key': key(), 'form': {'f_pmweb_no': 'PMWEB-ROUND3', 'f_pmx_pdf': [pmx_pdf]}},
        )
    )
    cb_pdf = _upload_file(client, login('wangfang'), 'cb.pdf')
    ok(
        client.post(
            f'/sys/workflow/instances/{third}/actions',
            headers=login('wangfang'),
            json={
                'action': 'approve',
                'key': key(),
                'form': {'f_tml_no': 'TML-ROUND3', 'f_cb_pdf': [cb_pdf], 'f_doc_status': 'approved'},
            },
        )
    )

    detail = ok(client.get(f'/sys/wir/{pk}', headers=headers))
    assert detail['flow_seq'] == 3, detail
    assert detail['flow_status'] == 'approved', detail
    assert str(detail['flow_instance_id']) == third, detail
    assert detail['flow_finished_time'] is not None, detail
    # 结束的实例没有「当前节点」（runtime_service._finish 会清掉）
    assert detail['flow_current_node_id'] is None, detail

    row = _find_list_row(client, headers, pk, description)
    assert row['flow_seq'] == 3, row
    assert row['flow_status'] == 'approved', row
    assert str(row['flow_instance_id']) == third, row
    assert row['flow_finished_time'] is not None, row
