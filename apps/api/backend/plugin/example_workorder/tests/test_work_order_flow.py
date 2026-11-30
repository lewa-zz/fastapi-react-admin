"""工单任务示例的端到端流程测试。

覆盖前面讲过的五件事：定义流程 → 发起 → 填表单（审批时）→ 审核 → 结束回调。
发起人 sunqiang，直属主管 zhaolei（dept_leader 解析），抄送走「抄送发起人」。

流程定义用真实的 `WORKORDER` code（`service.start_for_biz` 里写死这个 code），
module 级建一次、两条测试共享（一条走通过、一条走驳回）。
"""

import pytest

from backend.plugin.example_workorder.flow import WORKORDER_CODE, WORKORDER_FORM, workorder_model
from backend.plugin.example_workorder.tests.conftest import key, ok


@pytest.fixture(scope='module')
def publish_workorder(client, token_headers):
    """定义流程：建 `WORKORDER` 流程定义 + 发布（两条测试共享这一份）。"""
    pk = ok(
        client.post(
            '/sys/workflow/definitions',
            headers=token_headers,
            json={
                'code': WORKORDER_CODE,
                'name': WORKORDER_CODE,
                'biz_type': 'workorder',
                'form': WORKORDER_FORM,
                'model': workorder_model(),
            },
        )
    )['id']
    ok(client.post(f'/sys/workflow/definitions/{pk}/publish', headers=token_headers))
    return WORKORDER_CODE


def test_create_and_approve_work_order(client, login, publish_workorder):
    # 发起：sunqiang 建工单并发起审批（业务审批：表单数据在工单表，不在审批表单）
    wo = ok(
        client.post(
            '/sys/work-orders',
            headers=login('sunqiang'),
            json={'title': '3楼机房装桥架', 'description': 'DC1 3楼机房A', 'priority': 'high'},
        )
    )
    assert wo['status'] == 'pending'
    assert wo['instance_id'] is not None

    # 审核：直属主管 zhaolei 同意，同时填「审批备注」、确认优先级（字段权限在主管节点 editable）
    ok(
        client.post(
            f'/sys/workflow/instances/{wo["instance_id"]}/actions',
            headers=login('zhaolei'),
            json={
                'action': 'approve',
                'key': key(),
                'opinion': '现场条件符合',
                'form': {'f_note': '已现场核查', 'f_priority': 'high'},
            },
        )
    )

    # 结束回调：流程 approved → WorkOrderHandler.on_finished 把工单 status 写回
    wo2 = ok(client.get(f'/sys/work-orders/{wo["id"]}', headers=login('sunqiang')))
    assert wo2['status'] == 'approved'


def test_reject_work_order(client, login, publish_workorder):
    # 驳回路径：流程 rejected → 工单 status 写回 rejected
    wo = ok(client.post('/sys/work-orders', headers=login('sunqiang'), json={'title': '临时工单'}))
    ok(
        client.post(
            f'/sys/workflow/instances/{wo["instance_id"]}/actions',
            headers=login('zhaolei'),
            json={'action': 'reject', 'key': key(), 'opinion': '条件不具备'},
        )
    )
    wo2 = ok(client.get(f'/sys/work-orders/{wo["id"]}', headers=login('sunqiang')))
    assert wo2['status'] == 'rejected'
