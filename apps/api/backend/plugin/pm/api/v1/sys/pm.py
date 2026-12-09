"""PM 单据编号（M1）接口 —— 预览下一个编号（不消耗号）。

最终路径 `/api/v1/sys/pm/*`（扩展级插件，prefix="/pm" 挂在 admin 的 /sys 下）。

⚠️ 这里**只暴露「预览」**，不暴露「取号」（`next_number` 会消耗一个号）：
M1 没有 `pm_si` / `pm_quote` 业务表，取号必须发生在 M3/M5 单据创建的**事务里**，
HTTP 单独取号会在「号发出去了、单据没建成」时留下空号。预览只读、不推进计数器。
真正的「取号」由 service 的 `next_number` 在业务事务内调用（T1–T3 已覆盖并发路径）。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from backend.common.pagination import DependsPagination, PageData
from backend.common.response.response_schema import ResponseSchemaModel, response_base
from backend.common.security.permission import RequestPermission
from backend.common.security.rbac import DependsRBAC
from backend.database.db import CurrentSession
from backend.plugin.pm.enums import PM_DOC_TYPE_VALUES, PM_PACK_VALUES
from backend.plugin.pm.schema.pm import GetPmDocSeqDetail, GetPmDocSeqNext
from backend.plugin.pm.service.doc_seq_service import doc_seq_service

router = APIRouter()

#: 项目代号 —— 编号格式写死 `BKK03-<DC>-DRT-<KIND>-<NNN>`，单项目系统（与种子/迁移同一口径）
PROJECT_CODE = 'BKK03'

#: 标段 / 单据类型的合法取值，从枚举生成 —— 手写第二份清单迟早和 `enums.py` 分叉。
#: 校验放在 Query 层（非法值 → 422，FastAPI 自己报），service 里的 `ValueError`
#: 就只剩「代码写错了」这一种来路，不必再翻译成给人看的 400
#: （业务错误统一用 `t()` 的硬纪律见 `apps/api/AGENTS.md`）
PACK_PATTERN = f'^({"|".join(sorted(PM_PACK_VALUES))})$'
DOC_TYPE_PATTERN = f'^({"|".join(sorted(PM_DOC_TYPE_VALUES))})$'


@router.get(
    '/doc-seqs',
    summary='单据编号序列列表',
    dependencies=[Depends(RequestPermission('pm:docseq:list')), DependsRBAC, DependsPagination],
)
async def get_doc_seqs(
    db: CurrentSession,
    dc: Annotated[str | None, Query(description='数据中心代号（不传=全部）')] = None,
    pack: Annotated[str | None, Query(description='标段（不传=全部）', pattern=PACK_PATTERN)] = None,
    doc_type: Annotated[str | None, Query(description='单据类型（不传=全部）', pattern=DOC_TYPE_PATTERN)] = None,
) -> ResponseSchemaModel[PageData[GetPmDocSeqDetail]]:
    """序列列表：每个 (DC × 标段 × 单据类型) 当前发到哪一号（只读）"""
    page_data = await doc_seq_service.get_doc_seq_list(db, dc=dc, pack=pack, doc_type=doc_type)
    return response_base.success(data=page_data)


@router.get(
    '/doc-seq/next',
    summary='预览下一个编号（不消耗号）',
    dependencies=[Depends(RequestPermission('pm:docseq:list')), DependsRBAC],
)
async def preview_doc_seq_next(
    db: CurrentSession,
    dc: Annotated[str, Query(description='数据中心代号（DC1–DC5）')],
    pack: Annotated[str, Query(description='标段（MAIN 主楼 / FITOUT）', pattern=PACK_PATTERN)],
    doc_type: Annotated[str, Query(description='单据类型（AUT 授权 / QIN 询价 / QTN 报价）', pattern=DOC_TYPE_PATTERN)],
) -> ResponseSchemaModel[GetPmDocSeqNext]:
    """预览下一个编号（例 `BKK03-DC1-DRT-AUT-004`），不推进计数器"""
    number = await doc_seq_service.peek_number(db, project=PROJECT_CODE, dc=dc, pack=pack, doc_type=doc_type)
    return response_base.success(data=GetPmDocSeqNext(number=number))
