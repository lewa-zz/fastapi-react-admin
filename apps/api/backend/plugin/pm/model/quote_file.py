"""报价单附件表。

表 `pm_quote_file` 记报价单挂的附件：`file_id` 指向 `sys_file`（文件本体走存储：本地 / 对象），
`kind` 区分附件类型（默认 `ATTACH`），`name` 是原始文件名快照。字段对齐 `model/si.py` 的 `PmSiFile`。

🔴 **不要给这个模型加 relationship。** `paging_data()` 序列化会碰未加载的关系属性 →
SQLAlchemy 惰性加载 → asyncpg 已离开 greenlet 上下文 → `MissingGreenlet` → 列表 500
（`plugin/materials/model/material.py` 记过同一条）。
"""

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, UniversalStr, id_key


class PmQuoteFile(Base):
    """BKK03 报价单附件"""

    __tablename__ = 'pm_quote_file'
    __table_args__ = (
        sa.Index('ix_pm_quote_file_quote_id', 'quote_id'),
        {'comment': 'BKK03 报价单附件'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    quote_id: Mapped[int] = mapped_column(sa.BigInteger, comment='报价单 ID')
    #: 指向 `sys_file.id`（文件本体走存储：本地 / 对象）
    file_id: Mapped[int] = mapped_column(sa.BigInteger, comment='文件 ID（sys_file）')
    kind: Mapped[str] = mapped_column(UniversalStr(16), comment='附件类型（ATTACH 附件）')
    #: 原始文件名快照：主文件改名不影响这条附件的展示名
    name: Mapped[str] = mapped_column(UniversalStr(255), comment='原始文件名（快照）')
