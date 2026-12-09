from datetime import datetime

from pydantic import ConfigDict, Field

from backend.common.schema import SchemaBase


class GetPmDocSeqNext(SchemaBase):
    """预览下一个编号的响应（M1 只读，不消耗号）"""

    number: str = Field(description='下一个编号（预览，不消耗号），例：BKK03-DC1-DRT-AUT-004')


class GetPmDocSeqDetail(SchemaBase):
    """序列行（列表用）

    ⚠️ **刻意不带 `id`**：雪花 ID 过 JSON 到前端会掉精度（仓库硬纪律 6：前端禁止
    `Number(id)`）。这一页没有详情 / 编辑入口，前端也不需要主键 —— 一行的唯一性由
    `(project, dc, pack, doc_type)` 这四列完整表达，前端拿它当 key。
    """

    model_config = ConfigDict(from_attributes=True)

    project: str = Field(description='项目代号（BKK03）')
    dc: str = Field(description='数据中心代号（DC1–DC5）')
    pack: str = Field(description='标段（MAIN 主楼 / FITOUT）')
    doc_type: str = Field(description='单据类型（AUT 授权 / QIN 询价 / QTN 报价）')
    prefix: str = Field(description='编号前缀（不含序号）')
    next_val: int = Field(description='下一个要发出的序号（001 起）')
    created_time: datetime = Field(description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')
