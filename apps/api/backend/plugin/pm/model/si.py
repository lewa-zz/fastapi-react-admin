"""SI 指令单主表 + 附件表。

表 `pm_si` 承载「我方发出的指令单」：编号（不可改，复用 M1 的 `pm_doc_seq` AUT 序列）、
楼栋 / 标段、标题、正文、状态（草稿 → 发出 → 归档）、确认信息。

- `si_no` 唯一 `(si_no, deleted)`；**创建后不可改**（Update DTO 里不放该字段，同 `pm_material.code`）。
  si_no 是 NOT NULL（建单时由编号服务在同一事务里生成），所以唯一约束不需要 mssql 的 NULL 筛选。
- `status` 存英文码（`DRAFT / ISSUED / CLOSED`），中文标签走 i18n；「确认后发出」落
  `confirmed_by` / `confirmed_at`，归档是 `status=CLOSED` + `archived=True`。
- 金额 / 时间口径：本表没有金额列；时间列一律 `TimeZone`。

表 `pm_si_file` 记 SI 挂的附件：`file_id` 指向 `sys_file`（文件本体走存储：本地 / 对象），
`kind` 区分 `ORDER`（指令正文）/ `ATTACH`（普通附件）/ `REPLY`（回函），`name` 是原始文件名快照。

🔴 **不要给这两个模型加 relationship。** `paging_data()` 序列化会碰未加载的关系属性 →
SQLAlchemy 惰性加载 → asyncpg 已离开 greenlet 上下文 → `MissingGreenlet` → 列表 500
（`plugin/materials/model/material.py` 记过同一条）。
"""

from datetime import datetime

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, TimeZone, UniversalStr, UniversalText, id_key


class PmSi(Base):
    """BKK03 SI 指令单"""

    __tablename__ = 'pm_si'
    __table_args__ = (
        sa.UniqueConstraint('si_no', 'deleted', name='uk_pm_si_no_deleted'),
        # 列表常态「按 DC + 标段 + 状态筛」，单列 + 组合索引一起服务
        sa.Index('ix_pm_si_dc_pack_status', 'dc', 'pack', 'status'),
        {'comment': 'BKK03 SI 指令单'},
    )

    # ⚠️ 列的声明顺序受 `MappedAsDataclass` 约束：带默认值的列不能排在不带默认值的
    # 列前面（否则 `non-default argument follows default argument`）。
    # `id` 靠 `sort_order=-999` 排最前，其余按「必填 → 带默认值」排。
    id: Mapped[id_key] = mapped_column(init=False)
    dc: Mapped[str] = mapped_column(UniversalStr(8), comment='数据中心代号（DC1–DC5）')
    pack: Mapped[str] = mapped_column(UniversalStr(16), comment='标段（MAIN 主楼 / FITOUT）')
    #: 指令单编号（BKK03-<DC>[-FITOUT]-DRT-AUT-<NNN>），创建后不可改
    si_no: Mapped[str] = mapped_column(UniversalStr(64), comment='指令单编号')
    title: Mapped[str] = mapped_column(UniversalStr(256), comment='指令标题')
    content: Mapped[str | None] = mapped_column(UniversalText, default=None, comment='指令内容')
    status: Mapped[str] = mapped_column(
        UniversalStr(16), default='DRAFT', comment='状态（DRAFT 草稿 / ISSUED 已发出 / CLOSED 已归档）'
    )
    issued_by: Mapped[str | None] = mapped_column(UniversalStr(128), default=None, comment='发出方')
    issued_no: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='发出方编号')
    issued_date: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='收到日期')
    reply_due: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='要求完成时间')
    confirmed_by: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='确认人')
    confirmed_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='确认时间')
    sent_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='发送时间')
    archived: Mapped[bool] = mapped_column(default=False, comment='是否归档')
    remark: Mapped[str | None] = mapped_column(UniversalStr(256), default=None, comment='备注')


class PmSiFile(Base):
    """BKK03 SI 指令单附件"""

    __tablename__ = 'pm_si_file'
    __table_args__ = (
        sa.Index('ix_pm_si_file_si_id', 'si_id'),
        {'comment': 'BKK03 SI 指令单附件'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    si_id: Mapped[int] = mapped_column(sa.BigInteger, comment='SI 指令单 ID')
    #: 指向 `sys_file.id`（文件本体走存储：本地 / 对象）
    file_id: Mapped[int] = mapped_column(sa.BigInteger, comment='文件 ID（sys_file）')
    kind: Mapped[str] = mapped_column(UniversalStr(16), comment='附件类型（ORDER 指令正文 / ATTACH 附件 / REPLY 回函）')
    #: 原始文件名快照：主文件改名不影响这条附件的展示名
    name: Mapped[str] = mapped_column(UniversalStr(255), comment='原始文件名（快照）')
