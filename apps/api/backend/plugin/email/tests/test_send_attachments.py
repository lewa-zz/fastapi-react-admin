"""邮件插件附件支持（纯扩展）的回归：无附件路径行为不变 + 有附件正确编码。

`send.py` 的 `render_message` / `send_email` 加了可选的 `attachments` 参数（默认 None）。
这条测试钉两件事：

1. **无附件路径不变**：`attachments` 不传时，渲染结果和原来一样 —— 单一 `MIMEText` 正文、
   没有任何 `MIMEApplication` 附件部分（验证码等既有调用路径不走附件，行为一字不改）。
2. **有附件正确编码**：附件确实是 `MIMEApplication`（`application/octet-stream` 或给定
   content_type），内容是**字节级**等值，非 ASCII 文件名走 RFC 2231 能被 `get_filename()` 还原。
"""

import asyncio

from email import message_from_bytes
from unittest.mock import AsyncMock, patch

from backend.plugin.email.utils.send import Attachment, render_message, send_email


def render(
    *, content: str | dict = '正文', template: str | None = None, attachments: list[Attachment] | None = None
) -> bytes:
    return asyncio.run(render_message('主题', 'from@example.com', content, template, attachments))


def test_no_attachments_path_is_unchanged() -> None:
    """不传 `attachments`：单一部分、纯文本、没有附件 —— 与既有验证码等调用路径一致"""
    raw = render(content='hello world')
    msg = message_from_bytes(raw)

    assert msg.get_content_type() == 'multipart/mixed'
    parts = msg.get_payload()
    assert len(parts) == 1, f'无附件时只能有正文一个部分，实际 {len(parts)} 个'
    body = parts[0]
    assert body.get_content_type() == 'text/plain'
    assert body.get_payload(decode=True).decode('utf-8') == 'hello world'
    # 没有任何 attachment 部分
    assert 'Content-Disposition' not in body or 'attachment' not in str(body['Content-Disposition'])


def test_html_template_path_unchanged() -> None:
    """模板路径（HTML）也不受附件参数影响"""

    from backend.core.path_conf import PLUGIN_DIR

    template_dir = PLUGIN_DIR / 'email' / 'templates'
    if not (template_dir / 'notification.html').is_file():
        # 模板不存在时跳过（仓库演进不该让这条挂）
        return

    raw = render(content={'key': 'value'}, template='notification.html')
    msg = message_from_bytes(raw)
    parts = msg.get_payload()
    assert len(parts) == 1
    assert parts[0].get_content_type() == 'text/html'


def test_attachment_is_a_mimeapplication_with_exact_bytes() -> None:
    """附件是 MIMEApplication，字节级等值，content_type 正确"""
    payload = b'%PDF-1.4 raw bytes \x00\x01\x02\x03'
    att = Attachment(filename='report.pdf', content=payload, content_type='application/pdf')

    raw = render(attachments=[att])
    msg = message_from_bytes(raw)
    parts = msg.get_payload()
    assert len(parts) == 2, parts

    att_part = parts[1]
    assert att_part.get_content_type() == 'application/pdf'
    assert att_part.get_filename() == 'report.pdf'
    assert att_part.get('Content-Disposition', '').startswith('attachment')
    assert att_part.get_payload(decode=True) == payload


def test_non_ascii_filename_is_rfc2231_decodable() -> None:
    """中文附件名走 RFC 2231，`get_filename()` 能还原成原文"""
    att = Attachment(filename='指令正文.pdf', content=b'content', content_type='application/pdf')

    raw = render(attachments=[att])
    msg = message_from_bytes(raw)
    parts = msg.get_payload()
    att_part = parts[1]
    assert att_part.get_filename() == '指令正文.pdf'


def test_default_content_type_is_octet_stream() -> None:
    """不传 content_type 时缺省 `application/octet-stream`"""
    att = Attachment(filename='data.bin', content=b'\x00\x01')
    raw = render(attachments=[att])
    msg = message_from_bytes(raw)
    assert msg.get_payload()[1].get_content_type() == 'application/octet-stream'


def test_send_email_passes_attachments_to_smtp() -> None:
    """`send_email` 把附件一路带到 SMTP 的 sendmail 字节里"""

    async def go() -> None:
        att = Attachment(filename='a.txt', content=b'ATTACH', content_type='text/plain')
        with (
            patch('backend.plugin.email.utils.send.load_email_config', AsyncMock()),
            patch('backend.plugin.email.utils.send.SMTP') as mock_smtp_cls,
        ):
            mock_client = mock_smtp_cls.return_value
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client.login = AsyncMock()
            mock_client.sendmail = AsyncMock()

            await send_email(None, 'a@example.com', '主题', '正文', attachments=[att])

            sent = mock_client.sendmail.await_args.args
            raw = sent[2]
            msg = message_from_bytes(raw)
            parts = msg.get_payload()
            assert len(parts) == 2
            assert parts[1].get_payload(decode=True) == b'ATTACH'

    asyncio.run(go())
