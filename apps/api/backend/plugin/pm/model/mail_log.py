"""邮件日志表（append-only）：每次 SI / 报价发信都落一行，成功 OK、失败 FAIL + 错误。"""

from datetime import datetime

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, TimeZone, UniversalStr, UniversalText, id_key


class PmMailLog(Base):
    """BKK03 邮件日志"""

    __tablename__ = 'pm_mail_log'
    __table_args__ = (
        sa.Index('ix_pm_mail_log_biz', 'biz_type', 'biz_id'),
        {'comment': 'BKK03 邮件日志'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    biz_type: Mapped[str] = mapped_column(UniversalStr(16), comment='业务类型（SI / QUOTE）')
    result: Mapped[str] = mapped_column(UniversalStr(16), comment='发送结果（OK 成功 / FAIL 失败）')
    biz_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='业务对象 ID')
    biz_no: Mapped[str | None] = mapped_column(UniversalStr(64), default=None, comment='业务单号')
    to_addrs: Mapped[str | None] = mapped_column(UniversalText, default=None, comment='收件人（多个逗号分隔）')
    cc_addrs: Mapped[str | None] = mapped_column(UniversalStr(512), default=None, comment='抄送（多个逗号分隔）')
    subject: Mapped[str | None] = mapped_column(UniversalStr(256), default=None, comment='邮件主题')
    file_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='附件文件 ID（sys_file）')
    error: Mapped[str | None] = mapped_column(UniversalText, default=None, comment='失败原因')
    sent_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='发送时间')
    operator_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='操作人 ID')
