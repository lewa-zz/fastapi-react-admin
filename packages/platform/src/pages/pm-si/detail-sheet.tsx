/*指令单详情抽屉：基本信息 + 附件（上传 / 列表）+ 确认 / 下发 / 归档*/
import * as React from "react"
import { useTranslation } from "react-i18next"
import { useQuery } from "@tanstack/react-query"
import {
  IconArchive,
  IconCheck,
  IconRefresh,
  IconSend,
  IconUpload,
} from "@tabler/icons-react"

import { formatDateTime } from "@admin/i18n"
import { Button } from "@admin/ui/components/button"
import { Descriptions, DescriptionItem } from "@admin/ui/components/descriptions"
import { QueryError } from "@admin/ui/components/query-error"
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@admin/ui/components/sheet"

import { Can } from "../../auth/can"
import { DetailIdRow, DetailSection } from "../_shared/detail-sheet"
import { siFilesQuery, useArchiveSi, useConfirmSi, useSendSi, useUploadSiFile, type Si } from "./api"

const STATUS_LABEL: Record<string, string> = {
  DRAFT: "草稿",
  ISSUED: "已发出",
  CLOSED: "已归档",
}

const PACK_LABEL: Record<string, string> = {
  MAIN: "主楼",
  FITOUT: "FITOUT",
}

export function SiDetailSheet({
  open,
  onOpenChange,
  si,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  si: Si | null
}) {
  const { t } = useTranslation()
  const confirm = useConfirmSi()
  const send = useSendSi()
  const archive = useArchiveSi()
  const upload = useUploadSiFile()
  const filesQuery = useQuery(siFilesQuery(si?.id ?? ""))
  const fileInputRef = React.useRef<HTMLInputElement>(null)

  if (!si) {
    return (
      <Sheet open={open} onOpenChange={onOpenChange}>
        <SheetContent />
      </Sheet>
    )
  }

  const files = filesQuery.data ?? []

  const onPickFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ""
    if (file) upload.mutate({ id: si.id, file, kind: "ATTACH" })
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-2xl">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <span>{si.title}</span>
            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground">
              {si.si_no}
            </span>
          </SheetTitle>
          <SheetDescription>
            {t("指令单详情与附件。确认后发出并邮件通知收件人；归档后状态变为已归档。")}
          </SheetDescription>
        </SheetHeader>

        <div className="flex flex-1 flex-col gap-5 overflow-y-auto px-4 py-2" data-testid="si-detail">
          <DetailSection title={t("基本信息")}>
            <DetailIdRow label={t("指令单 ID")} value={si.id} labelWidth="w-24" />
            <Descriptions columns={2}>
              <DescriptionItem label={t("编号")} value={si.si_no} mono />
              <DescriptionItem label={t("状态")} value={STATUS_LABEL[si.status] ?? si.status} />
              <DescriptionItem label={t("楼栋")} value={si.dc} />
              <DescriptionItem label={t("标段")} value={PACK_LABEL[si.pack] ?? si.pack} />
              <DescriptionItem label={t("发出方")} value={si.issued_by ?? "—"} />
              <DescriptionItem label={t("收到日期")} value={si.issued_date ? formatDateTime(si.issued_date) : "—"} />
              <DescriptionItem label={t("要求完成时间")} value={si.reply_due ? formatDateTime(si.reply_due) : "—"} />
              <DescriptionItem label={t("确认人")} value={si.confirmed_by ?? "—"} />
              <DescriptionItem label={t("确认时间")} value={si.confirmed_at ? formatDateTime(si.confirmed_at) : "—"} />
              <DescriptionItem label={t("发送时间")} value={si.sent_at ? formatDateTime(si.sent_at) : "—"} />
              <DescriptionItem label={t("创建时间")} value={formatDateTime(si.created_time)} />
            </Descriptions>
          </DetailSection>

          {si.content ? (
            <DetailSection title={t("指令内容")}>
              <p className="whitespace-pre-wrap text-sm">{si.content}</p>
            </DetailSection>
          ) : null}

          {si.remark ? (
            <DetailSection title={t("备注")}>
              <p className="text-sm">{si.remark}</p>
            </DetailSection>
          ) : null}

          <DetailSection title={t("附件")}>
            <div className="mb-2 flex justify-end gap-2">
              <Can perm="pm:si:send" fallback={null}>
                <input
                  ref={fileInputRef}
                  type="file"
                  className="hidden"
                  onChange={onPickFile}
                />
                <Button
                  variant="outline"
                  size="sm"
                  disabled={upload.isPending}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <IconUpload className="size-4" />
                  {t("上传附件")}
                </Button>
              </Can>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => filesQuery.refetch()}
                disabled={filesQuery.isFetching}
              >
                <IconRefresh className={filesQuery.isFetching ? "size-4 animate-spin" : "size-4"} />
                {t("刷新")}
              </Button>
            </div>

            {filesQuery.isError ? (
              <QueryError error={filesQuery.error} onRetry={() => filesQuery.refetch()} />
            ) : files.length === 0 ? (
              <p className="py-4 text-center text-sm text-muted-foreground">{t("还没有附件")}</p>
            ) : (
              <ul className="divide-y rounded-md border">
                {files.map((f) => (
                  <li key={f.id} className="flex items-center justify-between px-3 py-2 text-sm">
                    <span className="truncate" title={f.name}>
                      {f.name}
                    </span>
                    <span className="ml-2 shrink-0 text-xs text-muted-foreground">{f.kind}</span>
                  </li>
                ))}
              </ul>
            )}
          </DetailSection>
        </div>

        <SheetFooter>
          <Can perm="pm:si:send" fallback={null}>
            <Button
              variant="outline"
              size="sm"
              disabled={archive.isPending}
              onClick={() => archive.mutate(si.id)}
            >
              <IconArchive className="size-4" />
              {t("归档")}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={send.isPending}
              onClick={() => send.mutate({ id: si.id })}
            >
              <IconSend className="size-4" />
              {t("下发")}
            </Button>
            <Button
              size="sm"
              disabled={confirm.isPending}
              onClick={() => confirm.mutate({ id: si.id })}
            >
              <IconCheck className="size-4" />
              {t("确认")}
            </Button>
          </Can>
          <SheetClose render={<Button variant="outline" type="button" />}>
            {t("关闭")}
          </SheetClose>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
