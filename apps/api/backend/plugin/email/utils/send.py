import dataclasses

from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from aiosmtplib import SMTP
from anyio import open_file
from jinja2 import Template
from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.log import log
from backend.core.conf import settings
from backend.core.path_conf import PLUGIN_DIR
from backend.plugin.email.utils.dynamic_config import load_email_config
from backend.utils.timezone import timezone


@dataclasses.dataclass(frozen=True)
class Attachment:
    """邮件附件（纯扩展：SI 指令单发信时把 rustfs 里的文件作为 MIMEApplication 附上）。

    - `filename`：收件人看到的附件名（原始文件名，非 ASCII 走 RFC 2231 编码）
    - `content`：附件字节
    - `content_type`：MIME 类型；缺省 `application/octet-stream`
    """

    filename: str
    content: bytes
    content_type: str = 'application/octet-stream'


def _attach_attachments(message: MIMEMultipart, attachments: list[Attachment] | None) -> None:
    """把附件逐个作为 `MIMEApplication` 挂到 multipart 上（`attachments=None` 时什么都不做）。"""
    for att in attachments or []:
        part = MIMEApplication(att.content, _subtype='octet-stream')
        # 非 ASCII 文件名（如中文附件名）走 RFC 2231 的三元组编码，否则裸名直接写
        filename = att.filename if att.filename.isascii() else ('utf-8', '', att.filename)
        part.add_header('Content-Disposition', 'attachment', filename=filename)
        if att.content_type:
            part.replace_header('Content-Type', att.content_type)
        message.attach(part)


async def render_message(
    subject: str,
    from_header: str,
    content: str | dict,
    template: str | None,
    attachments: list[Attachment] | None = None,
) -> bytes:
    """
    渲染邮件内容

    :param subject: 邮件内容主题
    :param from_header: 邮件来源
    :param content: 邮件内容
    :param template: 邮件内容模板
    :param attachments: 附件（MIMEApplication），缺省 None = 无附件，既有调用路径行为不变
    :return:
    """
    message = MIMEMultipart()
    message['Subject'] = subject
    message['From'] = from_header
    message['date'] = timezone.now().strftime('%a, %d %b %Y %H:%M:%S %z')

    if template:
        async with await open_file(PLUGIN_DIR / 'email' / 'templates' / template, encoding='utf-8') as f:
            html = Template(await f.read(), enable_async=True)
        mail_body = MIMEText(await html.render_async(**content), 'html', 'utf-8')
    else:
        mail_body = MIMEText(content, 'plain', 'utf-8')

    message.attach(mail_body)
    _attach_attachments(message, attachments)

    return message.as_bytes()


async def send_email(
    db: AsyncSession,
    recipients: str | list[str],
    subject: str,
    content: str | dict,
    template: str | None = None,
    attachments: list[Attachment] | None = None,
) -> None:
    """
    发送电子邮件

    :param db: 数据库会话
    :param recipients: 邮件接收者
    :param subject: 邮件内容主题
    :param content: 邮件内容
    :param template: 邮件内容模板
    :param attachments: 附件（MIMEApplication），缺省 None = 无附件，既有调用路径行为不变
    :return:
    """
    await load_email_config(db)

    try:
        message = await render_message(subject, settings.EMAIL_USERNAME, content, template, attachments)
        smtp_client = SMTP(
            hostname=settings.EMAIL_HOST,
            port=settings.EMAIL_PORT,
            use_tls=settings.EMAIL_SSL,
        )
        async with smtp_client:
            await smtp_client.login(settings.EMAIL_USERNAME, settings.EMAIL_PASSWORD)
            await smtp_client.sendmail(settings.EMAIL_USERNAME, recipients, message)
    except Exception as e:
        # 🔴 (issue #64) 原来这里只记日志、函数照常返回 None——调用方
        # （比如 send_email_captcha）没有任何办法知道发信失败了，无条件
        # response_base.success()，客户端收到 200 却等一封永远不会到达的
        # 邮件。凭据错误/中转不可达/网络超时都会走到这里，属于"服务端失败
        # 被伪装成成功"的那类问题（硬纪律 9），必须往上抛，让调用方决定
        # 怎么回应客户端，而不是在这里悄悄吞掉
        log.error(f'电子邮件发送失败：{e}')
        raise errors.GatewayError(msg=t('error.email.send_failed')) from e
