"""工作量主数据接口（M5）。

最终路径 `/api/v1/sys/pm/work-items`（扩展级插件，prefix="/pm" 挂在 admin 的 /sys 下）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from backend.common.pagination import DependsPagination, PageData, SortingParams, sorting_dep
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.permission import RequestPermission
from backend.common.security.rbac import DependsRBAC
from backend.database.db import CurrentSession, CurrentSessionTransaction
from backend.plugin.pm.schema.work_item import (
    CreatePmWorkItemParam,
    DeletePmWorkItemParam,
    GetPmWorkItemDetail,
    UpdatePmWorkItemParam,
)
from backend.plugin.pm.service.work_item_service import pm_work_item_service

router = APIRouter()

#: 列表接口允许的排序字段（白名单 —— 校验在 `sorting_dep` 里做）
WORK_ITEM_SORTABLE_FIELDS = frozenset({'id', 'code', 'dc', 'discipline', 'name_cn', 'created_time', 'updated_time'})


@router.get(
    '/work-items',
    summary='分页获取工作量项',
    dependencies=[Depends(RequestPermission('pm:work:list')), DependsRBAC, DependsPagination],
)
async def get_work_items(
    db: CurrentSession,
    sorting: Annotated[SortingParams, sorting_dep(WORK_ITEM_SORTABLE_FIELDS)],
    dc: Annotated[str | None, Query(description='数据中心代号（不传=全部）')] = None,
    discipline: Annotated[str | None, Query(description='专业（不传=全部）')] = None,
    active: Annotated[bool | None, Query(description='是否启用（不传=全部）')] = None,
    search: Annotated[str | None, Query(description='搜索（编号 / 中文名 / 英文名 / 专业）')] = None,
) -> ResponseSchemaModel[PageData[GetPmWorkItemDetail]]:
    page_data = await pm_work_item_service.get_work_item_list(
        db=db,
        dc=dc,
        discipline=discipline,
        active=active,
        search=search,
        order_by=sorting.order_by,
        order=sorting.order,
    )
    return response_base.success(data=page_data)


@router.get(
    '/work-items/{pk}',
    summary='获取工作量项详情',
    dependencies=[Depends(RequestPermission('pm:work:list')), DependsRBAC],
)
async def get_work_item(
    db: CurrentSession, pk: Annotated[int, Path(description='工作量项 ID')]
) -> ResponseSchemaModel[GetPmWorkItemDetail]:
    data = await pm_work_item_service.get_work_item(db=db, pk=pk)
    return response_base.success(data=data)


@router.post(
    '/work-items',
    summary='创建工作量项',
    dependencies=[Depends(RequestPermission('pm:work:add')), DependsRBAC],
)
async def create_work_item(
    db: CurrentSessionTransaction, obj: CreatePmWorkItemParam
) -> ResponseSchemaModel[GetPmWorkItemDetail]:
    item = await pm_work_item_service.create_work_item(db=db, obj=obj)
    return response_base.success(data=GetPmWorkItemDetail.model_validate(item))


@router.put(
    '/work-items/{pk}',
    summary='更新工作量项',
    dependencies=[Depends(RequestPermission('pm:work:edit')), DependsRBAC],
)
async def update_work_item(
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='工作量项 ID')],
    obj: UpdatePmWorkItemParam,
) -> ResponseModel:
    count = await pm_work_item_service.update_work_item(db=db, pk=pk, obj=obj)
    if count > 0:
        return response_base.success()
    return response_base.fail()


@router.delete(
    '/work-items',
    summary='批量删除工作量项',
    dependencies=[Depends(RequestPermission('pm:work:del')), DependsRBAC],
)
async def delete_work_items(db: CurrentSessionTransaction, obj: DeletePmWorkItemParam) -> ResponseModel:
    count = await pm_work_item_service.delete_work_items(db=db, pks=obj.pks)
    if count > 0:
        return response_base.success()
    return response_base.fail()
