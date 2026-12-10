"""SI 指令单 + 附件的请求 / 响应模型。

🔴 **`UpdatePmSiParam` 刻意不含 `si_no`**（T4）：编号由后端在创建时生成，一旦落库不可改。
前端即使把 `si_no` 原样传回来，也会被 pydantic 忽略 —— 更新走的是部分更新（`exclude_unset`），
`si_no` 根本不进 Update DTO。
"""

from datetime import datetime
from decimal import Decimal

from pydantic import ConfigDict, Field

from backend.common.schema import ColumnLengthChecked, SchemaBase
from backend.plugin.pm.model.si import PmSi


class CreatePmSiParam(ColumnLengthChecked, SchemaBase):
    __sa_model__ = PmSi

    dc: str = Field(description='数据中心代号（DC1–DC5）')
    pack: str = Field(description='标段（MAIN 主楼 / FITOUT）')
    title: str = Field(description='指令标题')
    content: str | None = Field(None, description='指令内容')
    issued_by: str | None = Field(None, description='发出方')
    issued_no: str | None = Field(None, description='发出方编号')
    issued_date: datetime | None = Field(None, description='收到日期')
    reply_due: datetime | None = Field(None, description='要求完成时间')
    remark: str | None = Field(None, description='备注')


class UpdatePmSiParam(ColumnLengthChecked, SchemaBase):
    __sa_model__ = PmSi

    dc: str | None = Field(None, description='数据中心代号（DC1–DC5）')
    pack: str | None = Field(None, description='标段（MAIN 主楼 / FITOUT）')
    title: str | None = Field(None, description='指令标题')
    content: str | None = Field(None, description='指令内容')
    status: str | None = Field(None, description='状态（DRAFT / ISSUED / CLOSED）')
    issued_by: str | None = Field(None, description='发出方')
    issued_no: str | None = Field(None, description='发出方编号')
    issued_date: datetime | None = Field(None, description='收到日期')
    reply_due: datetime | None = Field(None, description='要求完成时间')
    archived: bool | None = Field(None, description='是否归档')
    remark: str | None = Field(None, description='备注')


class DeletePmSiParam(SchemaBase):
    pks: list[int] = Field(description='指令单 ID 列表')


class SendPmSiParam(SchemaBase):
    """下发（发邮件）请求：收件人 / 抄送地址。可空 —— 不传就用往来单位里默认的收件人。"""

    to_addrs: list[str] | None = Field(None, description='收件邮箱（不传则取往来单位默认收件人）')
    cc_addrs: list[str] | None = Field(None, description='抄送邮箱')


class GetPmSiDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='指令单 ID')
    si_no: str = Field(description='指令单编号')
    dc: str = Field(description='数据中心代号')
    pack: str = Field(description='标段')
    title: str = Field(description='指令标题')
    content: str | None = Field(None, description='指令内容')
    status: str = Field(description='状态')
    issued_by: str | None = Field(None, description='发出方')
    issued_no: str | None = Field(None, description='发出方编号')
    issued_date: datetime | None = Field(None, description='收到日期')
    reply_due: datetime | None = Field(None, description='要求完成时间')
    confirmed_by: str | None = Field(None, description='确认人')
    confirmed_at: datetime | None = Field(None, description='确认时间')
    sent_at: datetime | None = Field(None, description='发送时间')
    archived: bool = Field(description='是否归档')
    remark: str | None = Field(None, description='备注')
    created_time: datetime = Field(description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')
    in_quote_no: str | None = Field(None, description='报入单号')
    out_quote_no: str | None = Field(None, description='报出单号')
    in_total_amount: Decimal | None = Field(None, description='报入价合计')
    out_total_amount: Decimal | None = Field(None, description='报出价合计')


class GetPmSiFileDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='附件记录 ID')
    si_id: int = Field(description='指令单 ID')
    file_id: int = Field(description='文件 ID（sys_file）')
    kind: str = Field(description='附件类型（ORDER / ATTACH / REPLY）')
    name: str = Field(description='原始文件名')
    created_time: datetime = Field(description='创建时间')
