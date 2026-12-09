"""SI / 报价发信服务：读存储里的附件 → 调 email 插件的 `send_email` → 写 `pm_mail_log`。

设计要点（对应 T11）：

- **发件参数从参数配置读**（`load_email_config`，email 插件内部会调），这里**不落盘、不写死**任何
  发件账号 / 密码。
- **邮件失败不能让接口 500**：`send_email` 抛 `GatewayError`（或任何异常）时，这里捕获、写一条
  `result=FAIL` + `error` 的 `pm_mail_log`，然后正常返回 —— 调用方（SI 的 confirm / send）照常 200。
  成功则写 `result=OK`。失败必须是**可见状态**（日志里有 FAIL 行），但**不阻断**业务动作本身。
- 附件逐个从 `sys_file` 所在存储（本地 / 对象）读字节，包装成 email 插件的 `Attachment`。
  单个附件读失败（对象丢了）只跳过该附件，不把整封信打挂。
"""

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.admin.service.file_service import file_service
from backend.app.admin.service.storage_service import storage_service
from backend.common.exception import errors
from backend.common.log import log
from backend.core.conf import settings
from backend.plugin.email.utils.dynamic_config import load_email_config
from backend.plugin.email.utils.send import Attachment, send_email
from backend.plugin.pm.enums import PmMailBizType, PmMailResult
from backend.plugin.pm.model import PmMailLog, PmQuote, PmSi
from backend.plugin.pm.model.si import PmSiFile
from backend.utils.storage_ops import content_type_from_key, iter_read


class PmMailService:
    """SI / 报价邮件发送服务。"""

    @staticmethod
    async def _read_attachment(db: AsyncSession, file_id: int) -> Attachment | None:
        """把一个 `sys_file` 读成邮件附件。对象丢失 / 读失败时返回 None（跳过，不整信打挂）。"""
        try:
            file = await file_service.get(db=db, pk=file_id)
            target = await storage_service.target_for_file(db=db, file=file)
            chunks = [chunk async for chunk in iter_read(target, file.path)]
            return Attachment(
                filename=file.original_name,
                content=b''.join(chunks),
                content_type=content_type_from_key(file.path),
            )
        except Exception as e:
            log.warning(f'读 SI 附件 {file_id} 失败，跳过：{e!s}')
            return None

    @staticmethod
    async def _build_attachments(db: AsyncSession, files: list[PmSiFile]) -> list[Attachment]:
        attachments: list[Attachment] = []
        for f in files:
            att = await PmMailService._read_attachment(db, f.file_id)
            if att is not None:
                attachments.append(att)
        return attachments

    @staticmethod
    def _render_si_content(si: PmSi) -> tuple[str, str]:
        """拼主题 + 正文（纯文本）。"""
        subject = f'[BKK03] SI 指令单 {si.si_no}：{si.title}'
        lines = [
            f'指令单编号：{si.si_no}',
            f'楼栋 / 标段：{si.dc} / {si.pack}',
            f'标题：{si.title}',
        ]
        if si.content:
            lines.extend(('', '指令内容：', si.content))
        if si.reply_due is not None:
            lines.extend(('', f'要求完成时间：{si.reply_due:%Y-%m-%d %H:%M}'))
        return subject, '\n'.join(lines)

    async def send_si(
        self,
        db: AsyncSession,
        *,
        si: PmSi,
        files: list[PmSiFile],
        to_addrs: list[str],
        cc_addrs: list[str] | None = None,
        operator_id: int | None = None,
    ) -> PmMailLog:
        """给一张 SI 发信：附件走存储（本地 / 对象），成功 / 失败都写 `pm_mail_log`，**不抛**（T11）。

        :param db: 会话（不提交 —— 事务归调用方；但日志行要在调用方事务里落库）
        :param si: 已加载的 SI
        :param files: 该 SI 的附件行
        :param to_addrs: 收件人
        :param cc_addrs: 抄送
        :param operator_id: 操作人
        :return: 新写的日志行
        """
        subject, content = self._render_si_content(si)
        attachments = await self._build_attachments(db, files)

        result = PmMailResult.ok.value
        error: str | None = None
        try:
            await send_email(
                db,
                list(to_addrs),
                subject,
                content,
                attachments=attachments or None,
            )
        except Exception as e:
            log.error(f'SI {si.si_no} 发信失败：{e!s}')
            result = PmMailResult.fail.value
            error = str(e)

        mail_log = PmMailLog(
            biz_type=PmMailBizType.si.value,
            biz_id=si.id,
            biz_no=si.si_no,
            to_addrs=','.join(to_addrs),
            cc_addrs=','.join(cc_addrs) if cc_addrs else None,
            subject=subject,
            file_id=files[0].file_id if files else None,
            result=result,
            error=error,
            operator_id=operator_id,
        )
        db.add(mail_log)
        await db.flush()
        return mail_log

    async def send_quote(
        self,
        db: AsyncSession,
        *,
        quote: PmQuote,
        to_addrs: list[str],
        cc_addrs: list[str] | None = None,
        operator_id: int | None = None,
        xlsx: bytes,
        filename: str,
    ) -> PmMailLog:
        """给一张报出报价单发信：附件是内存里导出的 xlsx（两 sheet、报出价），**不落库、不发 PDF**。

        成功 / 失败都写 `pm_mail_log`（biz_type=QUOTE），**不抛**（同 `send_si`）。
        """
        subject = f'[BKK03] 报出报价单 {quote.quote_no}'
        lines = [
            f'报价单编号：{quote.quote_no}',
            f'楼栋 / 标段：{quote.dc} / {quote.pack}',
        ]
        if quote.currency:
            lines.append(f'币种：{quote.currency}')
        if quote.remark:
            lines.extend(('', '备注：', quote.remark))
        content = '\n'.join(lines)

        attachments = [
            Attachment(
                filename=filename,
                content=xlsx,
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            )
        ]

        result = PmMailResult.ok.value
        error: str | None = None
        try:
            await send_email(db, list(to_addrs), subject, content, attachments=attachments)
        except Exception as e:
            log.error(f'报出报价单 {quote.quote_no} 发信失败：{e!s}')
            result = PmMailResult.fail.value
            error = str(e)

        mail_log = PmMailLog(
            biz_type=PmMailBizType.quote.value,
            biz_id=quote.id,
            biz_no=quote.quote_no,
            to_addrs=','.join(to_addrs),
            cc_addrs=','.join(cc_addrs) if cc_addrs else None,
            subject=subject,
            file_id=None,
            result=result,
            error=error,
            operator_id=operator_id,
        )
        db.add(mail_log)
        await db.flush()
        return mail_log

    async def send_test(
        self,
        db: AsyncSession,
        *,
        to_addrs: list[str],
        subject: str,
        content: str,
        operator_id: int | None = None,
    ) -> PmMailLog:
        """测试邮件：直接发一封纯文本，成功 / 失败都写 `pm_mail_log`（biz 留空）。

        密码未配置（`EMAIL_PASSWORD` 空）→ 明确报 400「未配置密码」，不静默成功、不 500。
        """
        await load_email_config(db)
        if not settings.EMAIL_PASSWORD:
            raise errors.RequestError(msg='未配置发件密码（EMAIL_PASSWORD），请先在参数配置中填写')
        result = PmMailResult.ok.value
        error: str | None = None
        try:
            await send_email(db, list(to_addrs), subject, content)
        except Exception as e:
            log.error(f'测试邮件发信失败：{e!s}')
            result = PmMailResult.fail.value
            error = str(e)

        mail_log = PmMailLog(
            biz_type=PmMailBizType.si.value,
            biz_id=None,
            biz_no=None,
            to_addrs=','.join(to_addrs),
            cc_addrs=None,
            subject=subject,
            result=result,
            error=error,
            operator_id=operator_id,
        )
        db.add(mail_log)
        await db.flush()
        return mail_log


pm_mail_service: PmMailService = PmMailService()
