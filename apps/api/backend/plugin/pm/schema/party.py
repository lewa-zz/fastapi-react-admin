"""往来单位 + 邮件日志的请求 / 响应模型。"""

from datetime import datetime

from pydantic import ConfigDict, Field

from backend.common.schema import ColumnLengthChecked, SchemaBase
from backend.plugin.pm.model.party import PmParty


class CreatePmPartyParam(ColumnLengthChecked, SchemaBase):
    __sa_model__ = PmParty

    name: str = Field(description='单位名称')
    role: str = Field(description='角色（SUBCON / CONSULTANT / OWNER / OTHER）')
    contact: str | None = Field(None, description='联系人')
    email: str | None = Field(None, description='收件邮箱（多行）')
    cc: str | None = Field(None, description='抄送邮箱')
    active: bool = Field(True, description='是否启用')


class UpdatePmPartyParam(ColumnLengthChecked, SchemaBase):
    __sa_model__ = PmParty

    name: str | None = Field(None, description='单位名称')
    role: str | None = Field(None, description='角色')
    contact: str | None = Field(None, description='联系人')
    email: str | None = Field(None, description='收件邮箱（多行）')
    cc: str | None = Field(None, description='抄送邮箱')
    active: bool | None = Field(None, description='是否启用')


class DeletePmPartyParam(SchemaBase):
    pks: list[int] = Field(description='往来单位 ID 列表')


class GetPmPartyDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='往来单位 ID')
    name: str = Field(description='单位名称')
    role: str = Field(description='角色')
    contact: str | None = Field(None, description='联系人')
    email: str | None = Field(None, description='收件邮箱（多行）')
    cc: str | None = Field(None, description='抄送邮箱')
    active: bool = Field(description='是否启用')
    created_time: datetime = Field(description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')


class GetPmMailLogDetail(SchemaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='日志 ID')
    biz_type: str = Field(description='业务类型')
    biz_id: int | None = Field(None, description='业务对象 ID')
    biz_no: str | None = Field(None, description='业务单号')
    to_addrs: str | None = Field(None, description='收件人')
    cc_addrs: str | None = Field(None, description='抄送')
    subject: str | None = Field(None, description='邮件主题')
    file_id: int | None = Field(None, description='附件文件 ID')
    result: str = Field(description='发送结果（OK / FAIL）')
    error: str | None = Field(None, description='失败原因')
    sent_at: datetime | None = Field(None, description='发送时间')
    operator_id: int | None = Field(None, description='操作人 ID')
    created_time: datetime = Field(description='创建时间')
