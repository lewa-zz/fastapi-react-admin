"""往来单位表（分包 / 顾问 / 业主等）。SI 发邮件时的收件人从这里取。"""

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, UniversalStr, UniversalText, id_key


class PmParty(Base):
    """BKK03 往来单位"""

    __tablename__ = 'pm_party'
    __table_args__ = (
        sa.UniqueConstraint('name', 'deleted', name='uk_pm_party_name_deleted'),
        {'comment': 'BKK03 往来单位'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    name: Mapped[str] = mapped_column(UniversalStr(128), comment='单位名称')
    role: Mapped[str] = mapped_column(
        UniversalStr(16), comment='角色（SUBCON 分包 / CONSULTANT 顾问 / OWNER 业主 / OTHER 其他）'
    )
    contact: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='联系人')
    #: 多行邮箱（一行一个），发信时按行拆分
    email: Mapped[str | None] = mapped_column(UniversalText, default=None, comment='收件邮箱（多行）')
    cc: Mapped[str | None] = mapped_column(UniversalStr(256), default=None, comment='抄送邮箱')
    active: Mapped[bool] = mapped_column(default=True, comment='是否启用')
