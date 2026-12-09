"""SI 指令单接口（M3）。

最终路径 `/api/v1/sys/pm/si*`（扩展级插件，prefix="/pm" 挂在 admin 的 /sys 下）。

路由声明顺序：`/export` 这类固定段放在 `/{pk}` **之前**（同 `plugin/materials`）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Path, Query, Request, UploadFile

from backend.common.pagination import DependsPagination, PageData, SortingParams, sorting_dep
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.permission import RequestPermission
from backend.common.security.rbac import DependsRBAC
from backend.database.db import CurrentSession, CurrentSessionTransaction
from backend.plugin.pm.enums import PM_PACK_VALUES, PM_SI_STATUS_VALUES
from backend.plugin.pm.schema.si import (
    CreatePmSiParam,
    DeletePmSiParam,
    GetPmSiDetail,
    GetPmSiFileDetail,
    SendPmSiParam,
    UpdatePmSiParam,
)
from backend.plugin.pm.service.si_service import pm_si_service

router = APIRouter()

#: 标段 / 状态的合法取值，从枚举生成（同 doc-seq 接口的 Query 校验口径）
PACK_PATTERN = '^(' + '|'.join(sorted(PM_PACK_VALUES)) + ')$'
STATUS_PATTERN = '^(' + '|'.join(sorted(PM_SI_STATUS_VALUES)) + ')$'

#: 列表接口允许的排序字段（白名单 —— 校验在 `sorting_dep` 里做）
SI_SORTABLE_FIELDS = frozenset({'id', 'si_no', 'dc', 'pack', 'status', 'created_time', 'updated_time'})


@router.get(
    '/si',
    summary='分页获取 SI 指令单',
    dependencies=[Depends(RequestPermission('pm:si:list')), DependsRBAC, DependsPagination],
)
async def get_sis(
    db: CurrentSession,
    sorting: Annotated[SortingParams, sorting_dep(SI_SORTABLE_FIELDS)],
    dc: Annotated[str | None, Query(description='数据中心代号（不传=全部）')] = None,
    pack: Annotated[str | None, Query(description='标段（不传=全部）', pattern=PACK_PATTERN)] = None,
    status: Annotated[str | None, Query(description='状态（不传=全部）', pattern=STATUS_PATTERN)] = None,
    search: Annotated[str | None, Query(description='搜索（编号 / 标题 / 发出方）')] = None,
) -> ResponseSchemaModel[PageData[GetPmSiDetail]]:
    page_data = await pm_si_service.get_si_list(
        db=db,
        dc=dc,
        pack=pack,
        status=status,
        search=search,
        order_by=sorting.order_by,
        order=sorting.order,
    )
    return response_base.success(data=page_data)


@router.get(
    '/si/{pk}',
    summary='获取 SI 指令单详情',
    dependencies=[Depends(RequestPermission('pm:si:list')), DependsRBAC],
)
async def get_si(
    db: CurrentSession, pk: Annotated[int, Path(description='指令单 ID')]
) -> ResponseSchemaModel[GetPmSiDetail]:
    data = await pm_si_service.get_si(db=db, pk=pk)
    return response_base.success(data=data)


@router.post(
    '/si',
    summary='创建 SI 指令单',
    dependencies=[Depends(RequestPermission('pm:si:add')), DependsRBAC],
)
async def create_si(db: CurrentSessionTransaction, obj: CreatePmSiParam) -> ResponseSchemaModel[GetPmSiDetail]:
    si = await pm_si_service.create_si(db=db, obj=obj)
    return response_base.success(data=GetPmSiDetail.model_validate(si))


@router.put(
    '/si/{pk}',
    summary='更新 SI 指令单',
    dependencies=[Depends(RequestPermission('pm:si:edit')), DependsRBAC],
)
async def update_si(
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='指令单 ID')],
    obj: UpdatePmSiParam,
) -> ResponseModel:
    count = await pm_si_service.update_si(db=db, pk=pk, obj=obj)
    if count > 0:
        return response_base.success()
    return response_base.fail()


@router.delete(
    '/si',
    summary='批量删除 SI 指令单',
    dependencies=[Depends(RequestPermission('pm:si:del')), DependsRBAC],
)
async def delete_sis(db: CurrentSessionTransaction, obj: DeletePmSiParam) -> ResponseModel:
    count = await pm_si_service.delete_sis(db=db, pks=obj.pks)
    if count > 0:
        return response_base.success()
    return response_base.fail()


@router.post(
    '/si/{pk}/confirm',
    summary='确认 SI（确认后发出并邮件通知）',
    dependencies=[Depends(RequestPermission('pm:si:send')), DependsRBAC],
)
async def confirm_si(
    request: Request,
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='指令单 ID')],
    obj: SendPmSiParam | None = None,
) -> ResponseSchemaModel[GetPmSiDetail]:
    si = await pm_si_service.confirm_si(
        db=db, pk=pk, confirmed_by=request.user.nickname, operator_id=request.user.id, obj=obj
    )
    return response_base.success(data=GetPmSiDetail.model_validate(si))


@router.post(
    '/si/{pk}/archive',
    summary='归档 SI（关闭）',
    dependencies=[Depends(RequestPermission('pm:si:send')), DependsRBAC],
)
async def archive_si(
    db: CurrentSessionTransaction, pk: Annotated[int, Path(description='指令单 ID')]
) -> ResponseSchemaModel[GetPmSiDetail]:
    si = await pm_si_service.archive_si(db=db, pk=pk)
    return response_base.success(data=GetPmSiDetail.model_validate(si))


@router.post(
    '/si/{pk}/send',
    summary='下发 SI（重新发送邮件）',
    dependencies=[Depends(RequestPermission('pm:si:send')), DependsRBAC],
)
async def send_si(
    request: Request,
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='指令单 ID')],
    obj: SendPmSiParam | None = None,
) -> ResponseSchemaModel[GetPmSiDetail]:
    si = await pm_si_service.send_si(db=db, pk=pk, operator_id=request.user.id, obj=obj)
    return response_base.success(data=GetPmSiDetail.model_validate(si))


@router.post(
    '/si/{pk}/files',
    summary='上传 SI 附件',
    dependencies=[Depends(RequestPermission('pm:si:send')), DependsRBAC],
)
async def upload_si_file(
    request: Request,
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='指令单 ID')],
    file: Annotated[UploadFile, File(description='附件文件')],
    kind: Annotated[str, Query(description='附件类型（ORDER / ATTACH / REPLY）')] = 'ATTACH',
) -> ResponseSchemaModel[GetPmSiFileDetail]:
    si_file = await pm_si_service.add_file(db=db, pk=pk, file=file, kind=kind, user_id=request.user.id)
    return response_base.success(data=GetPmSiFileDetail.model_validate(si_file))


@router.get(
    '/si/{pk}/files',
    summary='SI 附件列表',
    dependencies=[Depends(RequestPermission('pm:si:list')), DependsRBAC],
)
async def list_si_files(
    db: CurrentSession, pk: Annotated[int, Path(description='指令单 ID')]
) -> ResponseSchemaModel[list[GetPmSiFileDetail]]:
    rows = await pm_si_service.list_files(db=db, pk=pk)
    return response_base.success(data=rows)
