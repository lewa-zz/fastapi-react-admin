/*指令单详情抽屉：基本信息 + 关联报价 + 附件（上传 / 列表 / 点击预览）+ 确认 / 下发 / 归档*/
import { useTranslation } from "react-i18next"
import { Link } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import {
  IconArchive,
  IconCheck,
  IconSend,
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
import { useTabPortalContainer } from "../../shell/tab-outlet"
import { DetailIdRow, DetailSection } from "../_shared/detail-sheet"
import { PmAttachments } from "./attachments"
import {
  siFilesQuery,
  siQuery,
  useArchiveSi,
  useConfirmSi,
  useSendSi,
  useUploadSiFile,
  type Si,
} from "./api"

const STATUS_LABEL: Record<string, string> = {
  DRAFT: "草稿",
  ISSUED: "已发出",
  CLOSED: "已归档",
}

const PACK_LABEL: Record<string, string> = {
  MAIN: "主楼",
  FITOUT: "FITOUT",
}

/** 金额按两位小数；没有关联单（`null`）显示「—」，0 照旧显示 0.00 */
function fmtAmount(value: number | string | null): string {
  if (value === null || value === "") return "—"
  const n = typeof value === "number" ? value : Number(value)
  return Number.isFinite(n) ? n.toFixed(2) : String(value)
}

export function SiDetailSheet({
  open,
  onOpenChange,
  si,
  onNavigate,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  si: Si | null
  /** 点「报入 / 报出单号」跳走时调：调用方要**卸载**本抽屉（不只是翻 open）。
   *  Link 的导航和 onOpenChange(false) 在同一次提交里落地，这个 tab 随即进后台、
   *  退场动画的 effect 被 `<Activity>` 销毁，只翻 open 会留下一个 data-closed 还画在屏幕上的抽屉 */
  onNavigate?: () => void
}) {
  const { t } = useTranslation()
  const container = useTabPortalContainer()
  const confirm = useConfirmSi()
  const send = useSendSi()
  const archive = useArchiveSi()
  const upload = useUploadSiFile()
  const filesQuery = useQuery(siFilesQuery(si?.id ?? ""))
  // 行里那几列是列表取数那一刻的快照，而「关联报价」是后端的聚合字段 ——
  // 别人刚建的报价单不会自己出现在旧列表里，所以打开时按 id 重取一次详情
  const detailQuery = useQuery(siQuery(si?.id ?? ""))

  if (!si) {
    return (
      <Sheet open={open} onOpenChange={onOpenChange}>
        <SheetContent />
      </Sheet>
    )
  }

  const current = detailQuery.data ?? si
  const files = filesQuery.data ?? []

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-2xl" container={container}>
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <span>{current.title}</span>
            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground">
              {current.si_no}
            </span>
          </SheetTitle>
          <SheetDescription>
            {t("指令单详情与附件。确认后发出并邮件通知收件人；归档后状态变为已归档。")}
          </SheetDescription>
        </SheetHeader>

        <div className="flex flex-1 flex-col gap-5 overflow-y-auto px-4 py-2" data-testid="si-detail">
          <DetailSection title={t("基本信息")}>
            <DetailIdRow label={t("指令单 ID")} value={current.id} labelWidth="w-24" />
            <Descriptions columns={2}>
              <DescriptionItem label={t("编号")} value={current.si_no} mono />
              <DescriptionItem label={t("状态")} value={t(STATUS_LABEL[current.status] ?? current.status)} />
              <DescriptionItem label={t("楼栋")} value={current.dc} />
              <DescriptionItem label={t("标段")} value={t(PACK_LABEL[current.pack] ?? current.pack)} />
              <DescriptionItem label={t("发出方")} value={current.issued_by ?? "—"} />
              <DescriptionItem label={t("发出方编号")} value={current.issued_no ?? "—"} mono />
              <DescriptionItem label={t("收到日期")} value={current.issued_date ? formatDateTime(current.issued_date) : "—"} />
              <DescriptionItem label={t("要求完成时间")} value={current.reply_due ? formatDateTime(current.reply_due) : "—"} />
              <DescriptionItem label={t("确认人")} value={current.confirmed_by ?? "—"} />
              <DescriptionItem label={t("确认时间")} value={current.confirmed_at ? formatDateTime(current.confirmed_at) : "—"} />
              <DescriptionItem label={t("发送时间")} value={current.sent_at ? formatDateTime(current.sent_at) : "—"} />
              <DescriptionItem label={t("创建时间")} value={formatDateTime(current.created_time)} />
            </Descriptions>
          </DetailSection>

          {/* 关联报价（后端聚合，只读）：一张 SI 可能对应一张报入 + 一张报出，
              没有关联单时四个字段都是 null，一律显示「—」而不是整块消失 */}
          <DetailSection title={t("关联报价")}>
            {detailQuery.isError ? (
              // 聚合字段取不到时说清楚，不要让人把「—」读成「确实没有关联报价」
              <QueryError error={detailQuery.error} onRetry={() => void detailQuery.refetch()} />
            ) : (
              <Descriptions columns={2}>
                <DescriptionItem label={t("报入单号")}>
                  {current.in_quote_no ? (
                    <Link
                      to="/project/pm/quote-in"
                      search={{ search: current.in_quote_no }}
                      className="min-w-0 truncate font-mono text-xs text-primary hover:underline"
                      title={current.in_quote_no}
                      onClick={() => onNavigate?.()}
                    >
                      {current.in_quote_no}
                    </Link>
                  ) : (
                    <span className="text-sm">—</span>
                  )}
                </DescriptionItem>
                <DescriptionItem label={t("报出单号")}>
                  {current.out_quote_no ? (
                    <Link
                      to="/project/pm/quote-out"
                      search={{ search: current.out_quote_no }}
                      className="min-w-0 truncate font-mono text-xs text-primary hover:underline"
                      title={current.out_quote_no}
                      onClick={() => onNavigate?.()}
                    >
                      {current.out_quote_no}
                    </Link>
                  ) : (
                    <span className="text-sm">—</span>
                  )}
                </DescriptionItem>
                <DescriptionItem label={t("报入合计")} value={fmtAmount(current.in_total_amount)} mono />
                <DescriptionItem label={t("报出合计")} value={fmtAmount(current.out_total_amount)} mono />
              </Descriptions>
            )}
          </DetailSection>

          {current.content ? (
            <DetailSection title={t("指令内容")}>
              <p className="whitespace-pre-wrap text-sm">{current.content}</p>
            </DetailSection>
          ) : null}

          {current.remark ? (
            <DetailSection title={t("备注")}>
              <p className="text-sm">{current.remark}</p>
            </DetailSection>
          ) : null}

          <DetailSection title={t("附件")}>
            <PmAttachments
              testId="si-attachments"
              rows={files}
              isPending={filesQuery.isPending}
              isError={filesQuery.isError}
              error={filesQuery.error}
              onRetry={() => void filesQuery.refetch()}
              refreshing={filesQuery.isFetching}
              uploadPerm="pm:si:send"
              onUpload={(file) => upload.mutate({ id: current.id, file, kind: "ATTACH" })}
              uploading={upload.isPending}
            />
          </DetailSection>
        </div>

        <SheetFooter>
          <Can perm="pm:si:send" fallback={null}>
            <Button
              variant="outline"
              size="sm"
              disabled={archive.isPending}
              onClick={() => archive.mutate(current.id)}
            >
              <IconArchive className="size-4" />
              {t("归档")}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={send.isPending}
              onClick={() => send.mutate({ id: current.id })}
            >
              <IconSend className="size-4" />
              {t("下发")}
            </Button>
            <Button
              size="sm"
              disabled={confirm.isPending}
              onClick={() => confirm.mutate({ id: current.id })}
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

/**
 * 抽取锚点 —— **永不调用**，只为让抽取器看见字面量。
 *
 * 本文件的这些标签表 —— `STATUS_LABEL` / `PACK_LABEL` 这两张表 —— 值都是中文原文，
 * 渲染处用 `t(常量[x])` 翻（同 `_shared/status.tsx` 的 `STATUS_META`）。
 * 但抽取器与 `i18n:check` 只认**字符串字面量**，静态分析看不进 `t(变量)`，
 * 所以在这里再列一遍。加新文案时记得同步，否则 `pnpm i18n:check` 不会提醒漏翻。
 */
export function _i18nExtractionAnchors(t: (k: string) => string) {
  return [t("草稿"), t("已发出"), t("已归档"), t("主楼")]
}
