"""报入报价单接口（M4）。

最终路径 `/api/v1/sys/pm/quote*`（扩展级插件，prefix="/pm" 挂在 admin 的 /sys 下）。

路由声明顺序：`/export`、`/{pk}/parse`、`/{pk}/confirm`、`/{pk}/items` 这类固定段放在
`/{pk}` **之前**。

⚠️ **不确认不写库**：`parse` 只出预览（零副作用）；真正写库只有 `confirm`（写行 +
改材料价 + 写 `pm_price_history`）。M4 不做报出（generate-out）、不发信（send）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Path, Query, Request, UploadFile
from fastapi.responses import Response

from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import DependsPagination, PageData, SortingParams, sorting_dep
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.permission import RequestPermission
from backend.common.security.rbac import DependsRBAC
from backend.core.conf import settings
from backend.database.db import CurrentSession, CurrentSessionTransaction
from backend.plugin.pm.enums import PM_PACK_VALUES, PM_QUOTE_STATUS_VALUES, PmQuoteDirection
from backend.plugin.pm.schema.quote import (
    AddPmQuoteItemParam,
    ConfirmPmQuoteParam,
    CreatePmQuoteParam,
    DeletePmQuoteItemParam,
    DeletePmQuoteParam,
    GetPmQuoteDetail,
    GetPmQuoteFileDetail,
    GetPmQuoteItemDetail,
    ParsePmQuoteResponse,
    QuoteLineSchema,
    SendPmQuoteParam,
    UpdatePmQuoteItemParam,
    UpdatePmQuoteItemsParam,
    UpdatePmQuoteParam,
)
from backend.plugin.pm.service.quote_export import build_quote_xlsx
from backend.plugin.pm.service.quote_out_service import quote_out_service
from backend.plugin.pm.service.quote_parser import parse_quote_bytes
from backend.plugin.pm.service.quote_service import QuoteLine, from_parsed, merge_lines, quote_service
from backend.utils.excel_ops import read_table_upload, xlsx_attachment

router = APIRouter()

#: 标段 / 状态的合法取值，从枚举生成（同 si 接口的 Query 校验口径）
PACK_PATTERN = '^(' + '|'.join(sorted(PM_PACK_VALUES)) + ')$'
STATUS_PATTERN = '^(' + '|'.join(sorted(PM_QUOTE_STATUS_VALUES)) + ')$'

#: 列表接口允许的排序字段（白名单 —— 校验在 `sorting_dep` 里做）
QUOTE_SORTABLE_FIELDS = frozenset({
    'id',
    'quote_no',
    'direction',
    'dc',
    'pack',
    'status',
    'created_time',
    'updated_time',
})


def _to_quote_lines(schemas: list[QuoteLineSchema]) -> list[QuoteLine]:
    """schema 行 → 服务层的 QuoteLine。"""
    return [
        QuoteLine(
            line_no=s.line_no,
            row_no=s.row_no,
            item_type=s.item_type,
            name=s.name,
            spec=s.spec,
            brand=s.brand,
            unit=s.unit,
            qty=s.qty,
            unit_price=s.unit_price,
            amount=s.amount,
            remark=s.remark,
            delivery=s.delivery,
            material_id=s.material_id,
            work_item_id=s.work_item_id,
            match_state=s.match_state,
            price_changed=s.price_changed,
            merge_note=s.merge_note,
        )
        for s in schemas
    ]


def _quote_line_to_schema(line: QuoteLine) -> QuoteLineSchema:
    """服务层 QuoteLine → 预览响应的 schema。"""
    return QuoteLineSchema(
        line_no=line.line_no,
        row_no=line.row_no,
        item_type=line.item_type,
        name=line.name,
        spec=line.spec,
        brand=line.brand,
        unit=line.unit,
        qty=line.qty,
        unit_price=line.unit_price,
        amount=line.amount,
        remark=line.remark,
        delivery=line.delivery,
        material_id=line.material_id,
        work_item_id=line.work_item_id,
        match_state=line.match_state,
        price_changed=line.price_changed,
        merge_note=line.merge_note,
        material_in_price=line.material_in_price,
    )


@router.get(
    '/quote',
    summary='分页获取报价单',
    dependencies=[Depends(RequestPermission('pm:quote:list')), DependsRBAC, DependsPagination],
)
async def get_quotes(
    db: CurrentSession,
    sorting: Annotated[SortingParams, sorting_dep(QUOTE_SORTABLE_FIELDS)],
    direction: Annotated[str | None, Query(description='方向（不传=全部）')] = None,
    dc: Annotated[str | None, Query(description='数据中心代号（不传=全部）')] = None,
    pack: Annotated[str | None, Query(description='标段（不传=全部）', pattern=PACK_PATTERN)] = None,
    status: Annotated[str | None, Query(description='状态（不传=全部）', pattern=STATUS_PATTERN)] = None,
    search: Annotated[str | None, Query(description='搜索（编号 / 对方编号 / 备注）')] = None,
) -> ResponseSchemaModel[PageData[GetPmQuoteDetail]]:
    page_data = await quote_service.get_quote_list(
        db=db,
        direction=direction,
        dc=dc,
        pack=pack,
        status=status,
        search=search,
        order_by=sorting.order_by,
        order=sorting.order,
    )
    return response_base.success(data=page_data)


@router.get(
    '/quote/{pk}/items',
    summary='报价单行列表',
    dependencies=[Depends(RequestPermission('pm:quote:list')), DependsRBAC],
)
async def get_quote_items(
    db: CurrentSession, pk: Annotated[int, Path(description='报价单 ID')]
) -> ResponseSchemaModel[list[GetPmQuoteItemDetail]]:
    rows = await quote_service.list_items(db=db, pk=pk)
    return response_base.success(data=[GetPmQuoteItemDetail.model_validate(r) for r in rows])


@router.post(
    '/quote/{pk}/items',
    summary='新增报价单明细行（报入 / 报出通用，SENT 后锁定）',
    dependencies=[Depends(RequestPermission('pm:quote:edit')), DependsRBAC],
)
async def add_quote_item(
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='报价单 ID')],
    obj: AddPmQuoteItemParam,
) -> ResponseSchemaModel[GetPmQuoteItemDetail]:
    item = await quote_service.add_item(db=db, pk=pk, obj=obj)
    return response_base.success(data=GetPmQuoteItemDetail.model_validate(item))


@router.put(
    '/quote/{pk}/items/{item_pk}',
    summary='更新报价单明细行（部分更新，SENT 后锁定）',
    dependencies=[Depends(RequestPermission('pm:quote:edit')), DependsRBAC],
)
async def update_quote_item(
    request: Request,
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='报价单 ID')],
    item_pk: Annotated[int, Path(description='报价行 ID')],
    obj: UpdatePmQuoteItemParam,
) -> ResponseSchemaModel[GetPmQuoteItemDetail]:
    item = await quote_service.update_item(
        db=db,
        pk=pk,
        item_pk=item_pk,
        obj=obj,
        operator_id=request.user.id,
        operator_name=request.user.nickname,
    )
    return response_base.success(data=GetPmQuoteItemDetail.model_validate(item))


@router.delete(
    '/quote/{pk}/items',
    summary='软删报价单明细行（SENT 后锁定）',
    dependencies=[Depends(RequestPermission('pm:quote:edit')), DependsRBAC],
)
async def delete_quote_items(
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='报价单 ID')],
    obj: DeletePmQuoteItemParam,
) -> ResponseModel:
    count = await quote_service.delete_items(db=db, pk=pk, pks=obj.pks)
    if count > 0:
        return response_base.success()
    return response_base.fail()


@router.post(
    '/quote/{pk}/files',
    summary='上传报价单附件',
    dependencies=[Depends(RequestPermission('pm:quote:edit')), DependsRBAC],
)
async def upload_quote_file(
    request: Request,
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='报价单 ID')],
    file: Annotated[UploadFile, File(description='附件文件')],
    kind: Annotated[str, Query(description='附件类型')] = 'ATTACH',
) -> ResponseSchemaModel[GetPmQuoteFileDetail]:
    quote_file = await quote_service.add_file(db=db, pk=pk, file=file, kind=kind, user_id=request.user.id)
    return response_base.success(data=GetPmQuoteFileDetail.model_validate(quote_file))


@router.get(
    '/quote/{pk}/files',
    summary='报价单附件列表',
    dependencies=[Depends(RequestPermission('pm:quote:list')), DependsRBAC],
)
async def list_quote_files(
    db: CurrentSession, pk: Annotated[int, Path(description='报价单 ID')]
) -> ResponseSchemaModel[list[GetPmQuoteFileDetail]]:
    rows = await quote_service.list_files(db=db, pk=pk)
    return response_base.success(data=rows)


@router.get(
    '/quote/{pk}',
    summary='获取报价单详情',
    dependencies=[Depends(RequestPermission('pm:quote:list')), DependsRBAC],
)
async def get_quote(
    db: CurrentSession, pk: Annotated[int, Path(description='报价单 ID')]
) -> ResponseSchemaModel[GetPmQuoteDetail]:
    data = await quote_service.get_quote_detail(db=db, pk=pk)
    return response_base.success(data=data)


@router.post(
    '/quote',
    summary='创建报价单',
    dependencies=[Depends(RequestPermission('pm:quote:add')), DependsRBAC],
)
async def create_quote(db: CurrentSessionTransaction, obj: CreatePmQuoteParam) -> ResponseSchemaModel[GetPmQuoteDetail]:
    quote = await quote_service.create_quote(
        db=db,
        direction=obj.direction,
        dc=obj.dc,
        pack=obj.pack,
        in_no=obj.in_no,
        si_id=obj.si_id,
        party_id=obj.party_id,
        remark=obj.remark,
    )
    return response_base.success(data=GetPmQuoteDetail.model_validate(quote))


@router.put(
    '/quote/{pk}',
    summary='更新报价单',
    dependencies=[Depends(RequestPermission('pm:quote:edit')), DependsRBAC],
)
async def update_quote(
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='报价单 ID')],
    obj: UpdatePmQuoteParam,
) -> ResponseModel:
    count = await quote_service.update_quote(db=db, pk=pk, obj=obj)
    if count > 0:
        return response_base.success()
    return response_base.fail()


@router.delete(
    '/quote',
    summary='批量删除报价单',
    dependencies=[Depends(RequestPermission('pm:quote:del')), DependsRBAC],
)
async def delete_quotes(db: CurrentSessionTransaction, obj: DeletePmQuoteParam) -> ResponseModel:
    count = await quote_service.delete_quotes(db=db, pks=obj.pks)
    if count > 0:
        return response_base.success()
    return response_base.fail()


@router.post(
    '/quote/{pk}/parse',
    summary='上传并解析报价单（零副作用，只出预览）',
    dependencies=[Depends(RequestPermission('pm:quote:add')), DependsRBAC],
)
async def parse_quote(
    db: CurrentSession,
    pk: Annotated[int, Path(description='报价单 ID')],
    file: Annotated[UploadFile, File(description='报价单文件（xlsx / pdf）')],
) -> ResponseSchemaModel[ParsePmQuoteResponse]:
    await quote_service.get_quote(db=db, pk=pk)  # 校验报价单存在
    raw, filename = await _read_quote_file(file)
    parsed = parse_quote_bytes(raw, filename)
    matched = await quote_service.match_lines(db=db, lines=[from_parsed(line) for line in parsed.lines])
    merged = merge_lines(matched)
    return response_base.success(
        data=ParsePmQuoteResponse(
            currency=parsed.currency,
            title=parsed.title,
            warnings=parsed.warnings,
            skipped_rows=parsed.skipped_rows,
            lines=[_quote_line_to_schema(line) for line in merged],
        )
    )


@router.post(
    '/quote/{pk}/confirm',
    summary='确认报价单（报入：写行 + 改材料价；报出：锁定行）',
    dependencies=[Depends(RequestPermission('pm:quote:edit')), DependsRBAC],
)
async def confirm_quote(
    request: Request,
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='报价单 ID')],
    obj: ConfirmPmQuoteParam | None = None,
) -> ResponseSchemaModel[GetPmQuoteDetail]:
    quote = await quote_service.get_quote(db=db, pk=pk)
    if quote.direction == PmQuoteDirection.out.value:
        result = await quote_out_service.confirm_out(db=db, pk=pk, confirmed_by=request.user.nickname)
    else:
        if obj is None or not obj.lines:
            raise errors.RequestError(msg=t('error.pm.quote_no_items', quote_no=quote.quote_no))
        result = await quote_service.confirm_quote(
            db=db,
            pk=pk,
            lines=_to_quote_lines(obj.lines),
            currency=obj.currency,
            confirmed_by=request.user.nickname,
            operator_id=request.user.id,
            operator_name=request.user.nickname,
        )
    return response_base.success(data=GetPmQuoteDetail.model_validate(result))


@router.post(
    '/quote/{pk}/generate-out',
    summary='由报入单生成报出单（1:1，加价率按类别可配置）',
    dependencies=[Depends(RequestPermission('pm:quote:add')), DependsRBAC],
)
async def generate_out(
    db: CurrentSessionTransaction, pk: Annotated[int, Path(description='报入单 ID')]
) -> ResponseSchemaModel[GetPmQuoteDetail]:
    quote = await quote_out_service.generate_out(db=db, pk=pk)
    return response_base.success(data=GetPmQuoteDetail.model_validate(quote))


@router.put(
    '/quote/{pk}/items',
    summary='报出单逐项改价（DRAFT 阶段，改价写价格历史）',
    dependencies=[Depends(RequestPermission('pm:quote:edit')), DependsRBAC],
)
async def update_quote_items(
    request: Request,
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='报价单 ID')],
    obj: UpdatePmQuoteItemsParam,
) -> ResponseSchemaModel[GetPmQuoteDetail]:
    quote = await quote_out_service.update_items(
        db=db,
        pk=pk,
        items=obj.items,
        operator_id=request.user.id,
        operator_name=request.user.nickname,
    )
    return response_base.success(data=GetPmQuoteDetail.model_validate(quote))


@router.post(
    '/quote/{pk}/send',
    summary='发送报出单（邮件带 xlsx 附件）',
    dependencies=[Depends(RequestPermission('pm:quote:edit')), DependsRBAC],
)
async def send_quote(
    request: Request,
    db: CurrentSessionTransaction,
    pk: Annotated[int, Path(description='报价单 ID')],
    obj: SendPmQuoteParam | None = None,
) -> ResponseSchemaModel[GetPmQuoteDetail]:
    quote = await quote_out_service.send_out(
        db=db,
        pk=pk,
        to_addrs=obj.to_addrs if obj else None,
        cc_addrs=obj.cc_addrs if obj else None,
        operator_id=request.user.id,
    )
    return response_base.success(data=GetPmQuoteDetail.model_validate(quote))


@router.get(
    '/quote/{pk}/export',
    summary='导出报价单（xlsx，Materials / Works 两个 sheet）',
    dependencies=[Depends(RequestPermission('pm:quote:export')), DependsRBAC],
)
async def export_quote(db: CurrentSession, pk: Annotated[int, Path(description='报价单 ID')]) -> Response:
    quote = await quote_service.get_quote(db=db, pk=pk)
    items = await quote_service.list_items(db=db, pk=pk)
    raw = build_quote_xlsx(quote, items)
    return xlsx_attachment(raw, f'{quote.quote_no}.xlsx')


async def _read_quote_file(file: UploadFile) -> tuple[bytes, str]:
    """按扩展名收文件字节。xlsx 走 `read_table_upload`（三道校验），pdf 走裸读 + 大小闸。"""
    filename = file.filename or ''
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext == 'xlsx':
        return await read_table_upload(file), filename
    if ext == 'pdf':
        raw = await file.read()
        if len(raw) > settings.TABLE_IMPORT_SIZE_MAX:
            raise errors.RequestError(
                msg=t('error.table.size_exceeded', size_mb=settings.TABLE_IMPORT_SIZE_MAX // 1024 // 1024)
            )
        return raw, filename
    raise errors.RequestError(msg='只支持 xlsx / pdf 格式的报价单文件')
