"""SI 指令单服务：CRUD + 确认 + 归档 + 附件（本地存储）+ 下发邮件。

关键口径：

- **编号**：创建时用 M1 的 `doc_seq_service.next_number(…, doc_type='AUT')` 在**同一个事务**里取号，
  号随单据一起提交 —— 单据写失败号跟着回滚，不空号。`si_no` 生成后不可改（Update DTO 没有该字段）。
- **确认**：`confirmed_by` / `confirmed_at` 落库，`DRAFT → ISSUED`，然后发信（确认后发出）。
- **归档**：`archived=True` + `status=CLOSED`。
- **附件**：走 `file_service.upload`（存储：本地 / 对象），`pm_si_file` 记 `file_id` + 快照名。
- **邮件**：走 `pm_mail_service.send_si`，失败写 `pm_mail_log` FAIL 但不阻断（T11）。
"""

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.admin.service.file_service import file_service
from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.pagination import paging_data
from backend.plugin.pm.crud.crud_party import pm_party_dao
from backend.plugin.pm.crud.crud_si import pm_si_dao, pm_si_file_dao
from backend.plugin.pm.enums import PM_SI_FILE_KIND_VALUES, PmQuoteDirection, PmSiFileKind, PmSiStatus
from backend.plugin.pm.model import PmQuote, PmSi, PmSiFile
from backend.plugin.pm.schema.si import (
    CreatePmSiParam,
    GetPmSiDetail,
    GetPmSiFileDetail,
    SendPmSiParam,
    UpdatePmSiParam,
)
from backend.plugin.pm.service.doc_seq_service import doc_seq_service
from backend.plugin.pm.service.mail_service import pm_mail_service
from backend.utils.timezone import timezone

#: 项目代号 —— 编号格式写死 `BKK03-<DC>[-FITOUT]-DRT-AUT-<NNN>`（与 M1 同一口径）
PROJECT_CODE = 'BKK03'


class PmSiService:
    # ── 查询 ──────────────────────────────────────────────────────────────────────

    @staticmethod
    async def _get(db: AsyncSession, pk: int) -> PmSi:
        si = await pm_si_dao.get(db, pk)
        if not si:
            raise errors.NotFoundError(msg=t('error.pm.si_not_found', pk=pk))
        return si

    async def get_si(self, db: AsyncSession, pk: int) -> GetPmSiDetail:
        si = await self._get(db, pk)
        detail = GetPmSiDetail.model_validate(si)
        # 聚合：查关联的报入 / 报出单，按 direction 填单号 + 合计（显式 select，不建 relationship）
        rows = (
            await db.execute(
                select(PmQuote.direction, PmQuote.quote_no, PmQuote.total_amount).where(
                    PmQuote.si_id == si.id, PmQuote.deleted == 0
                )
            )
        ).all()
        for direction, quote_no, total_amount in rows:
            if direction == PmQuoteDirection.in_.value:
                detail.in_quote_no = quote_no
                detail.in_total_amount = total_amount
            elif direction == PmQuoteDirection.out.value:
                detail.out_quote_no = quote_no
                detail.out_total_amount = total_amount
        return detail

    async def get_si_list(
        self,
        db: AsyncSession,
        *,
        dc: str | None = None,
        pack: str | None = None,
        status: str | None = None,
        search: str | None = None,
        order_by: str = 'id',
        order: str = 'asc',
    ) -> dict:
        stmt = await pm_si_dao.get_select(
            dc=dc, pack=pack, status=status, search=search, order_by=order_by, order=order
        )
        return await paging_data(db, stmt)

    # ── 写 ────────────────────────────────────────────────────────────────────────

    async def create_si(self, db: AsyncSession, obj: CreatePmSiParam) -> PmSi:
        si_no = await doc_seq_service.next_number(db, project=PROJECT_CODE, dc=obj.dc, pack=obj.pack, doc_type='AUT')
        si = PmSi(
            dc=obj.dc,
            pack=obj.pack,
            si_no=si_no,
            title=obj.title,
            content=obj.content,
            issued_by=obj.issued_by,
            issued_no=obj.issued_no,
            issued_date=obj.issued_date,
            reply_due=obj.reply_due,
            remark=obj.remark,
        )
        db.add(si)
        await db.flush()
        return si

    async def update_si(self, db: AsyncSession, pk: int, obj: UpdatePmSiParam) -> int:
        await self._get(db, pk)
        return await pm_si_dao.update(db, pk, obj)

    async def delete_sis(self, db: AsyncSession, pks: list[int]) -> int:
        return await pm_si_dao.delete(db, pks)

    # ── 确认 / 归档 ───────────────────────────────────────────────────────────────

    async def confirm_si(
        self,
        db: AsyncSession,
        pk: int,
        *,
        confirmed_by: str,
        operator_id: int | None,
        obj: SendPmSiParam | None = None,
    ) -> PmSi:
        """确认后发出：落确认人 / 时间，`DRAFT → ISSUED`，然后发信（收件人从请求或往来单位取）。"""
        si = await self._get(db, pk)
        si.confirmed_by = confirmed_by
        si.confirmed_at = timezone.now()
        if si.status == PmSiStatus.draft.value:
            si.status = PmSiStatus.issued.value
        await self._send(db, si=si, obj=obj, operator_id=operator_id)
        return si

    async def archive_si(self, db: AsyncSession, pk: int) -> PmSi:
        si = await self._get(db, pk)
        si.archived = True
        si.status = PmSiStatus.closed.value
        return si

    # ── 下发（发邮件）──────────────────────────────────────────────────────────────

    async def send_si(
        self,
        db: AsyncSession,
        pk: int,
        *,
        operator_id: int | None,
        obj: SendPmSiParam | None = None,
    ) -> PmSi:
        si = await self._get(db, pk)
        await self._send(db, si=si, obj=obj, operator_id=operator_id)
        si.sent_at = timezone.now()
        return si

    async def _send(self, db: AsyncSession, *, si: PmSi, obj: SendPmSiParam | None, operator_id: int | None) -> None:
        """取收件人 → 发信 → 写 `pm_mail_log`。收件人空则 400（不写日志）。"""
        to_addrs = (obj.to_addrs if obj and obj.to_addrs else None) or await self._default_recipients(db)
        if not to_addrs:
            raise errors.RequestError(msg=t('error.pm.si_no_recipients', si_no=si.si_no))
        cc_addrs = obj.cc_addrs if obj else None
        files = await pm_si_file_dao.list_by_si(db, si.id)
        await pm_mail_service.send_si(
            db=db,
            si=si,
            files=files,
            to_addrs=to_addrs,
            cc_addrs=cc_addrs,
            operator_id=operator_id,
        )

    @staticmethod
    async def _default_recipients(db: AsyncSession) -> list[str]:
        """从启用的往来单位里收集收件邮箱（多行 / 逗号拆分）。"""
        rows = await pm_party_dao.get_select(active=True)
        addrs: list[str] = []
        for party in (await db.scalars(rows)).all():
            for line in (party.email or '').replace(',', '\n').splitlines():
                value = line.strip()
                if value and value not in addrs:
                    addrs.append(value)
        return addrs

    # ── 附件 ──────────────────────────────────────────────────────────────────────

    async def add_file(
        self,
        db: AsyncSession,
        pk: int,
        *,
        file: UploadFile,
        kind: str,
        user_id: int,
    ) -> PmSiFile:
        si = await self._get(db, pk)
        if kind not in PM_SI_FILE_KIND_VALUES:
            kind = PmSiFileKind.attach.value
        saved = await file_service.upload(db=db, file=file, user_id=user_id)
        si_file = PmSiFile(si_id=si.id, file_id=saved.id, kind=kind, name=saved.original_name)
        db.add(si_file)
        await db.flush()
        return si_file

    async def list_files(self, db: AsyncSession, pk: int) -> list[GetPmSiFileDetail]:
        await self._get(db, pk)
        rows = await pm_si_file_dao.list_by_si(db, pk)
        return [GetPmSiFileDetail.model_validate(row) for row in rows]


pm_si_service: PmSiService = PmSiService()
