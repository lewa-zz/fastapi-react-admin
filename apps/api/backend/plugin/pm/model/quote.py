"""报价单（报入 + 报出一张表）+ 报价行 + 工作量项。

表 `pm_quote` 同时承载「报入」（分包报给我们，direction=IN）与「报出」（我们报给
业主，direction=OUT）两种单据 —— 方案 §2.5 定的一张表，不拆两张。M4 只实现 IN。

- `quote_no` 唯一 `(quote_no, deleted)`；**创建后不可改**（Update DTO 里不放该字段）。
  编号由 M1 的 `pm_doc_seq` 在创建事务里取（IN 用 QIN、OUT 用 QTN）。
- `total_amount` 是后端算的只读缓存列，改行必重算。
- 金额一律 `Numeric(14, 4)` + `Mapped[Decimal | None]`：`Mapped[float]` 在
  SQLAlchemy 2.1 会映射成 `Double`，SQL Server 上 `test_model_matches_migrations` 会红。

表 `pm_quote_item` 是报价的**行**。列 `item_type`（`MATERIAL` / `WORK`）区分
「材料部分 / 工作量部分」两段，不另加 section 列。`material_id` / `work_item_id`
二选一。快照列（`code_snapshot` / `name_snapshot` / `unit` / `in_price_snapshot`）在
确认时落库，主数据之后改名 / 改价不影响历史单据。

表 `pm_work_item` 是工作量主数据（M4 只建表，不实现 CRUD —— 工作量匹配属后续里程碑）。

🔴 **不要给这三个模型加 relationship。** `paging_data()` 序列化会碰未加载的关系属性 →
`MissingGreenlet` → 列表 500（`plugin/materials/model/material.py` 记过同一条）。
"""

from datetime import datetime
from decimal import Decimal

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.enums import DataBaseType
from backend.common.model import Base, TimeZone, UniversalStr, UniversalText, id_key
from backend.core.conf import settings

#: `material_id` / `work_item_id` 二选一且都可空，SQL Server 的 UNIQUE 约束认为多个
#: NULL 彼此相等 —— 普通唯一约束下第二条 material_id 为 NULL 的行插不进去（报价里
#: 工作量行和「待确认材料」行的 material_id 就是 NULL）。写法同 `pm_material` 的
#: `_CODE_UNIQUE`：SQL Server 下改用只对非 NULL 生效的筛选唯一索引。
_QUOTE_ITEM_UNIQUE = (
    sa.Index(
        'uk_pm_quote_item',
        'quote_id',
        'item_type',
        'material_id',
        'deleted',
        unique=True,
        mssql_where=sa.text('material_id IS NOT NULL'),
    )
    if DataBaseType.sqlserver == settings.DATABASE_TYPE
    else sa.UniqueConstraint('quote_id', 'item_type', 'material_id', 'work_item_id', 'deleted', name='uk_pm_quote_item')
)


class PmQuote(Base):
    """BKK03 报价单（报入 / 报出）"""

    __tablename__ = 'pm_quote'
    __table_args__ = (
        sa.UniqueConstraint('quote_no', 'deleted', name='uk_pm_quote_no_deleted'),
        # 「一张报入单只能生成一张报出单」（一期 1:1）。`source_quote_id` 仅 OUT 有值、其余为 NULL，
        # 而 SQL Server 认为多个 NULL 彼此相等 —— 同 `_QUOTE_ITEM_UNIQUE` 的写法，mssql 用筛选唯一索引。
        (
            sa.Index(
                'uk_pm_quote_source_quote_id_deleted',
                'source_quote_id',
                'deleted',
                unique=True,
                mssql_where=sa.text('source_quote_id IS NOT NULL'),
            )
            if DataBaseType.sqlserver == settings.DATABASE_TYPE
            else sa.UniqueConstraint('source_quote_id', 'deleted', name='uk_pm_quote_source_quote_id_deleted')
        ),
        # 列表常态「按方向 + DC + 标段 + 状态筛」
        sa.Index('ix_pm_quote_direction_dc_pack_status', 'direction', 'dc', 'pack', 'status'),
        {'comment': 'BKK03 报价单（报入 / 报出）'},
    )

    # ⚠️ 列声明顺序受 `MappedAsDataclass` 约束：带默认值的列不能排在不带默认值的列前面。
    id: Mapped[id_key] = mapped_column(init=False)
    direction: Mapped[str] = mapped_column(UniversalStr(8), comment='方向（IN 报入 / OUT 报出）')
    dc: Mapped[str] = mapped_column(UniversalStr(8), comment='数据中心代号（DC1–DC5）')
    pack: Mapped[str] = mapped_column(UniversalStr(16), comment='标段（MAIN 主楼 / FITOUT）')
    #: 报价单编号（BKK03-<DC>[-FITOUT]-DRT-QIN/QTN-<NNN>），创建后不可改
    quote_no: Mapped[str] = mapped_column(UniversalStr(64), comment='报价单编号')
    in_no: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='对方编号（仅报入，可空）')
    si_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='关联 SI 指令单 ID')
    #: 报出单对应的报入单 ID（仅 OUT 有值，唯一 —— 一张报入单只能生成一张报出单）
    source_quote_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='来源报入单 ID')
    party_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='往来单位 ID')
    status: Mapped[str] = mapped_column(
        UniversalStr(16), default='DRAFT', comment='状态（DRAFT 草稿 / CONFIRMED 已确认 / SENT 已发送 / CLOSED 已归档）'
    )
    currency: Mapped[str] = mapped_column(UniversalStr(8), default='RMB', server_default='RMB', comment='币种')
    total_amount: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='汇总金额（后端算）')
    confirmed_by: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='确认人')
    confirmed_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='确认时间')
    sent_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='发送时间')
    remark: Mapped[str | None] = mapped_column(UniversalStr(256), default=None, comment='备注')


class PmQuoteItem(Base):
    """BKK03 报价单行（材料 / 工作量）"""

    __tablename__ = 'pm_quote_item'
    __table_args__ = (
        _QUOTE_ITEM_UNIQUE,
        sa.Index('ix_pm_quote_item_quote_id', 'quote_id'),
        {'comment': 'BKK03 报价单行（材料 / 工作量）'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    quote_id: Mapped[int] = mapped_column(sa.BigInteger, comment='报价单 ID')
    line_no: Mapped[int] = mapped_column(sa.Integer, comment='行号')
    name_snapshot: Mapped[str] = mapped_column(UniversalStr(256), comment='名称（快照）')
    item_type: Mapped[str | None] = mapped_column(
        UniversalStr(16), default=None, comment='类型（MATERIAL 材料 / WORK 工作量；空=待确认）'
    )
    material_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='材料 ID')
    work_item_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='工作量项 ID')
    code_snapshot: Mapped[str | None] = mapped_column(UniversalStr(16), default=None, comment='材料编号（快照）')
    spec_snapshot: Mapped[str | None] = mapped_column(UniversalText, default=None, comment='规格（快照）')
    brand_snapshot: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='品牌（快照）')
    unit: Mapped[str | None] = mapped_column(UniversalStr(32), default=None, comment='单位（快照）')
    qty: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='数量')
    unit_price: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(14, 4), default=None, comment='综合单价（= 材料单价 + 人工单价，后端算）'
    )
    amount: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='金额（后端算）')
    merge_note: Mapped[str | None] = mapped_column(UniversalStr(512), default=None, comment='合并说明')
    in_price_snapshot: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(14, 4), default=None, comment='材料报入价（快照）'
    )
    source_item_id: Mapped[int | None] = mapped_column(
        sa.BigInteger, default=None, comment='来源行 ID（报出引用报入行）'
    )
    #: 报出加价率（百分比，如 15.0000 = 加价 15%）。NULL = 加价率未配置（按 0% 生成）
    markup_rate: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(14, 4), default=None, comment='材料加价率（%，空=未配置）'
    )
    price_changed: Mapped[bool] = mapped_column(default=False, comment='是否手工调价')
    match_state: Mapped[str | None] = mapped_column(
        UniversalStr(16),
        default=None,
        comment='材料匹配状态（MATCHED / NO_MATERIAL / PRICE_UPDATE / PRICE_CONFLICT）',
    )
    material_unit_price: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='材料单价')
    labor_unit_price: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='人工单价')
    labor_match_state: Mapped[str | None] = mapped_column(
        UniversalStr(16),
        default=None,
        comment='人工匹配状态（MATCHED / NO_MATERIAL / PRICE_UPDATE / PRICE_CONFLICT）',
    )
    labor_in_price_snapshot: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(14, 4), default=None, comment='人工报入价快照'
    )
    labor_markup_rate: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(14, 4), default=None, comment='人工加价率（%，空=未配置）'
    )


class PmWorkItem(Base):
    """BKK03 工作量项"""

    __tablename__ = 'pm_work_item'
    __table_args__ = (
        sa.UniqueConstraint('code', 'deleted', name='uk_pm_work_item_code_deleted'),
        {'comment': 'BKK03 工作量项'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    #: `code` 非空且不可改（M5.1 收口：M4 建表时误做成可空，可空唯一键会允许多个 NULL）
    code: Mapped[str] = mapped_column(UniversalStr(16), comment='工作量项编号（WK-001）')
    name_cn: Mapped[str] = mapped_column(UniversalStr(128), comment='中文名')
    #: `dc` / `discipline` 允许为空：还没归到具体楼 / 专业的工作量也要能先录进来
    dc: Mapped[str | None] = mapped_column(UniversalStr(8), default=None, comment='数据中心代号（DC1–DC5）')
    discipline: Mapped[str | None] = mapped_column(
        UniversalStr(64), default=None, comment='专业（电气 / 给排水 / 弱电…）'
    )
    name_en: Mapped[str | None] = mapped_column(UniversalStr(256), default=None, comment='英文名')
    unit: Mapped[str | None] = mapped_column(UniversalStr(32), default=None, comment='单位')
    qty: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='数量')
    in_price: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='报入价')
    out_price: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 4), default=None, comment='报出价')
    remark: Mapped[str | None] = mapped_column(UniversalStr(256), default=None, comment='备注')
    active: Mapped[bool] = mapped_column(default=True, comment='是否启用')


#: 报价行快照里「主数据变了历史单据不变」的那几列 —— 确认时从匹配到的材料复制过来，
#: 之后材料改名 / 改价都不动这行（T9）
QUOTE_ITEM_SNAPSHOT_FIELDS = ('code_snapshot', 'name_snapshot', 'unit', 'in_price_snapshot')
