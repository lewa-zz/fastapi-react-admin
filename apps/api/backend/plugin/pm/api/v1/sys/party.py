"""往来单位接口（M3）。

最终路径 `/api/v1/sys/pm/parties*`（扩展级插件，prefix="/pm" 挂在 admin 的 /sys 下）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from backend.common.pagination import DependsPagination, PageData, SortingParams, sorting_dep
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.permission import RequestPermission
from backend.common.security.rbac import DependsRBAC
from backend.database.db import CurrentSession, CurrentSessionTransaction
from backend.plugin.pm.enums import PM_PARTY_ROLE_VALUES
from backend.plugin.pm.schema.party import (
    CreatePmPartyParam,
    DeletePmPartyParam,
    GetPmPartyDetail,
    UpdatePmPartyParam,
)
from backend.plugin.pm.service.party_service import pm_party_service

router = APIRouter()

ROLE_PATTERN = '^(' + '|'.join(sorted(PM_PARTY_ROLE_VALUES)) + ')$'

PARTY_SORTABLE_FIELDS = frozenset({'id', 'name', 'role', 'created_time', 'updated_time'})


@router.get(
    '/parties',
    summary='分页获取往来单位',
    dependencies=[Depends(RequestPermission('pm:party:list')), DependsRBAC, DependsPagination],
)
async def get_parties(
    db: CurrentSession,
    sorting: Annotated[SortingParams, sorting_dep(PARTY_SORTABLE_FIELDS)],
    role: Annotated[str | None, Query(description='角色（不传=全部）', pattern=ROLE_PATTERN)] = None,
    active: Annotated[bool | None, Query(description='是否启用（不传=全部）')] = None,
    search: Annotated[str | None, Query(description='搜索（名称 / 联系人）')] = None,
) -> ResponseSchemaModel[PageData[GetPmPartyDetail]]:
    page_data = await pm_party_service.get_party_list(
        db=db, role=role, active=active, search=search, order_by=sorting.order_by, order=sorting.order
    )
    return response_base.success(data=page_data)


@router.get(
    '/parties/{pk}',
    summary='获取往来单位详情',
    dependencies=[Depends(RequestPermission('pm:party:list')), DependsRBAC],
)
async def get_party(
    db: CurrentSession, pk: Annotated[int, Path(description='往来单位 ID')]
) -> ResponseSchemaModel[GetPmPartyDetail]:
    data = await pm_party_service.get_party(db=db, pk=pk)
    return response_base.success(data=data)


@router.post(
    '/parties',
    summary='创建往来单位',
    dependencies=[Depends(RequestPermission('pm:party:add')), DependsRBAC],
)
async def create_party(db: CurrentSessionTransaction, obj: CreatePmPartyParam) -> ResponseSchemaModel[GetPmPartyDetail]:
    party = await pm_party_service.create_party(db=db, obj=obj)
    return response_base.success(data=GetPmPartyDetail.model_validate(party))


@router.put(
    '/parties/{pk}',
    summary='更新往来单位',
    dependencies=[Depends(RequestPermission('pm:party:edit')), DependsRBAC],
)
async def update_party(
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='往来单位 ID')],
    obj: UpdatePmPartyParam,
) -> ResponseModel:
    count = await pm_party_service.update_party(db=db, pk=pk, obj=obj)
    if count > 0:
        return response_base.success()
    return response_base.fail()


@router.delete(
    '/parties',
    summary='批量删除往来单位',
    dependencies=[Depends(RequestPermission('pm:party:del')), DependsRBAC],
)
async def delete_parties(db: CurrentSessionTransaction, obj: DeletePmPartyParam) -> ResponseModel:
    count = await pm_party_service.delete_parties(db=db, pks=obj.pks)
    if count > 0:
        return response_base.success()
    return response_base.fail()
