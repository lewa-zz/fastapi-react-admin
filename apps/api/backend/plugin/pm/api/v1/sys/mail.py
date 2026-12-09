"""邮件日志 + 测试邮件接口（M3）。

最终路径 `/api/v1/sys/pm/mails*`（扩展级插件，prefix="/pm" 挂在 admin 的 /sys 下）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from backend.common.pagination import DependsPagination, PageData, paging_data
from backend.common.response.response_schema import ResponseSchemaModel, response_base
from backend.common.security.permission import RequestPermission
from backend.common.security.rbac import DependsRBAC
from backend.database.db import CurrentSession, CurrentSessionTransaction
from backend.plugin.pm.crud.crud_party import pm_mail_log_dao
from backend.plugin.pm.enums import PM_MAIL_BIZ_TYPE_VALUES
from backend.plugin.pm.schema.party import GetPmMailLogDetail
from backend.plugin.pm.service.mail_service import pm_mail_service

router = APIRouter()

BIZ_TYPE_PATTERN = '^(' + '|'.join(sorted(PM_MAIL_BIZ_TYPE_VALUES)) + ')$'


@router.get(
    '/mails',
    summary='分页获取邮件日志',
    dependencies=[Depends(RequestPermission('pm:mail:list')), DependsRBAC, DependsPagination],
)
async def get_mails(
    db: CurrentSession,
    biz_type: Annotated[str | None, Query(description='业务类型（不传=全部）', pattern=BIZ_TYPE_PATTERN)] = None,
    biz_id: Annotated[int | None, Query(description='业务对象 ID（不传=全部）')] = None,
) -> ResponseSchemaModel[PageData[GetPmMailLogDetail]]:
    stmt = await pm_mail_log_dao.get_select(biz_type=biz_type, biz_id=biz_id)
    page_data = await paging_data(db, stmt)
    return response_base.success(data=page_data)


@router.post(
    '/mails/test',
    summary='发送测试邮件',
    dependencies=[Depends(RequestPermission('pm:mail:test')), DependsRBAC],
)
async def test_mail(
    request: Request,
    db: CurrentSessionTransaction,
    to_addrs: Annotated[str, Query(description='收件邮箱（多个逗号分隔）')],
    subject: Annotated[str, Query(description='邮件主题')] = 'BKK03 邮件测试',
    content: Annotated[str, Query(description='邮件正文')] = '这是一封来自 BKK03 项目管理系统的测试邮件。',
) -> ResponseSchemaModel[GetPmMailLogDetail]:
    mail_log = await pm_mail_service.send_test(
        db=db,
        to_addrs=[a.strip() for a in to_addrs.split(',') if a.strip()],
        subject=subject,
        content=content,
        operator_id=request.user.id,
    )
    return response_base.success(data=GetPmMailLogDetail.model_validate(mail_log))
