"""PM 材料价格变动历史模型（append-only）。

表 `pm_price_history` 只追加、不 update / delete（接口层没有这两个动词）：
每一次「改价」都落一行，`old_value` / `new_value` 记录改前改后，`source_type` 必填
（`QUOTE | SUBCON | MARKET | CONTRACT | MANUAL`），`source_no` 记录来源单号。

- `field` 记被改的是哪个价格字段（`market_price | in_price | out_price | price`）；
  M2 只改 `in_price`（报入价），其余字段留给 M4/M5
- `material_code` 是**快照** —— 主数据之后改编号，历史行不受影响（同 quote_item 的快照口径）
- 索引 `(material_id, id)`：一张报价单确认后批量写 N 行（同 `source_no` 归组），
  按材料查历史时走它

🔴 **不要给这个模型加 relationship。** `paging_data()` 序列化会碰未加载的关系属性 →
`MissingGreenlet` → 列表 500（同 `PmMaterial`）。
"""

from decimal import Decimal

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, UniversalStr, id_key


class PmPriceHistory(Base):
    """BKK03 材料价格变动历史（append-only）"""

    __tablename__ = 'pm_price_history'
    __table_args__ = (
        # 按材料查历史 + 按材料的时间序翻页，走这条组合索引
        sa.Index('ix_pm_price_history_material_id_id', 'material_id', 'id'),
        sa.Index('ix_pm_price_history_work_item_id_id', 'work_item_id', 'id'),
        {'comment': 'BKK03 材料价格变动历史'},
    )

    # ⚠️ 列的声明顺序受 `MappedAsDataclass` 约束：带默认值的列不能排在不带默认值的列前面。
    # `id` 靠 `sort_order=-999` 排最前，其余按「必填 → 可空」排。
    id: Mapped[id_key] = mapped_column(init=False)
    field: Mapped[str] = mapped_column(UniversalStr(16), comment='价格字段（market_price|in_price|out_price|price）')
    source_type: Mapped[str] = mapped_column(
        UniversalStr(16), comment='来源类型（QUOTE|SUBCON|MARKET|CONTRACT|MANUAL）'
    )
    material_id: Mapped[int | None] = mapped_column(sa.BigInteger, index=True, default=None, comment='材料 ID')
    #: 工作量行改价时记这里；与 `material_id` **必居其一**（service 层校验，不建 DB CHECK）
    work_item_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='工作量项 ID')
    material_code: Mapped[str | None] = mapped_column(UniversalStr(16), default=None, comment='材料编号（快照）')
    old_value: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='改前价格')
    new_value: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='改后价格')
    source_no: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='来源单号')
    source_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='来源行 ID')
    dc: Mapped[str | None] = mapped_column(UniversalStr(8), default=None, comment='数据中心代号（DC1–DC5，可空）')
    operator_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='操作人 ID')
    operator_name: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='操作人姓名')
    remark: Mapped[str | None] = mapped_column(UniversalStr(256), default=None, comment='备注')
