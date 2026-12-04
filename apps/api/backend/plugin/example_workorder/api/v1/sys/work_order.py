from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

import backend.plugin.example_workorder.handler  # ruff: ignore[unused-import]  # 注册 WorkOrderHandler（副作用 import）

from backend.common.pagination import DependsPagination, PageData, SortingParams, sorting_dep
from backend.common.response.response_schema import ResponseSchemaModel, response_base
from backend.common.security.permission import RequestPermission
from backend.common.security.rbac import DependsRBAC
from backend.database.db import CurrentSession, CurrentSessionTransaction
from backend.plugin.example_workorder.schema.work_order import CreateWorkOrderParam, GetWorkOrderDetail
from backend.plugin.example_workorder.service.work_order_service import work_order_service
from backend.plugin.workflow.service.runtime_service import Actor

router = APIRouter()

#: 列表接口允许的排序字段（白名单 —— 校验在 `sorting_dep` 里做，防 SQL 注入）
WORK_ORDER_SORTABLE_FIELDS = frozenset({'id', 'title', 'priority', 'status', 'created_time', 'updated_time'})


@router.get(
    '',
    summary='分页获取工单',
    dependencies=[Depends(RequestPermission('workorder:list')), DependsRBAC, DependsPagination],
)
async def get_work_orders(
    db: CurrentSession,
    sorting: Annotated[SortingParams, sorting_dep(WORK_ORDER_SORTABLE_FIELDS)],
) -> ResponseSchemaModel[PageData[GetWorkOrderDetail]]:
    data = await work_order_service.get_list(db=db, order_by=sorting.order_by, order=sorting.order)
    return response_base.success(data=data)


@router.get(
    '/{pk}',
    summary='获取单条工单详情',
    dependencies=[Depends(RequestPermission('workorder:list')), DependsRBAC],
)
async def get_work_order(
    db: CurrentSession, pk: Annotated[int, Path(description='工单 ID')]
) -> ResponseSchemaModel[GetWorkOrderDetail]:
    data = await work_order_service.get(db=db, pk=pk)
    return response_base.success(data=data)


@router.post(
    '',
    summary='创建工单并发起审批',
    dependencies=[Depends(RequestPermission('workorder:add')), DependsRBAC],
)
async def create_work_order(
    request: Request,
    db: CurrentSessionTransaction,
    obj: CreateWorkOrderParam,
) -> ResponseSchemaModel[GetWorkOrderDetail]:
    actor = Actor.from_user(request.user)
    wo = await work_order_service.create_and_start(db=db, obj=obj, actor=actor)
    return response_base.success(data=GetWorkOrderDetail.model_validate(wo))
