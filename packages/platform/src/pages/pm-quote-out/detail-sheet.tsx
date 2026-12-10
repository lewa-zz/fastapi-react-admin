/*报出报价单详情抽屉：行列表（报入价 / 加价率 / 报出价）+ 逐项改价（DRAFT）+ 确认 + 发送 + 导出*/
import * as React from "react"
import { useTranslation } from "react-i18next"
import { Link } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import { IconCheck, IconDownload, IconLoader2, IconSend } from "@tabler/icons-react"

import { formatDateTime } from "@admin/i18n"
import { Button } from "@admin/ui/components/button"
import { Descriptions, DescriptionItem } from "@admin/ui/components/descriptions"
import { Input } from "@admin/ui/components/input"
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
import { EmptyCell } from "../_shared/cells"
import { DetailIdRow, DetailSection } from "../_shared/detail-sheet"
import { PmAttachments } from "../pm-si/attachments"
import {
  downloadQuote,
  quoteFilesQuery,
  quoteItemsQuery,
  quoteQuery,
  toNumber,
  useConfirmOut,
  useSendQuote,
  useUpdateQuoteItems,
  useUploadQuoteFile,
  type Quote,
} from "./api"

const STATUS_LABEL: Record<string, string> = {
  DRAFT: "草稿",
  CONFIRMED: "已确认",
  SENT: "已发送",
  CLOSED: "已归档",
}

function Fmt({ value }: { value: number | string | null }) {
  const n = toNumber(value)
  if (n === null) return <EmptyCell />
  return <span className="tabular-nums">{n.toFixed(4)}</span>
}

function Markup({ value }: { value: number | string | null }) {
  const { t } = useTranslation()
  const n = toNumber(value)
  if (n === null) return <span className="text-amber-600">{t("加价率未配置")}</span>
  return <span className="tabular-nums text-emerald-600">{n.toFixed(2)}%</span>
}

export function QuoteOutDetailSheet({
  open,
  onOpenChange,
  quote,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  quote: Quote | null
}) {
  const { t } = useTranslation()
  // 抽屉里能跳到指令单：portal 挂进本 tab 的根节点，切走时跟着一起隐藏（见 shell 分册）
  const container = useTabPortalContainer()
  const detailQuery = useQuery(quoteQuery(quote?.id ?? ""))
  const itemsQuery = useQuery(quoteItemsQuery(quote?.id ?? ""))
  const filesQuery = useQuery(quoteFilesQuery(quote?.id ?? ""))
  const updateItems = useUpdateQuoteItems()
  const confirm = useConfirmOut()
  const send = useSendQuote()
  const upload = useUploadQuoteFile()

  const [prices, setPrices] = React.useState<Record<string, string>>({})
  const [recipients, setRecipients] = React.useState("")
  const [err, setErr] = React.useState<string | null>(null)

  const rows = itemsQuery.data ?? []

  React.useEffect(() => {
    setErr(null)
    setPrices({})
    setRecipients("")
  }, [quote?.id])

  if (!quote) {
    return (
      <Sheet open={open} onOpenChange={onOpenChange}>
        <SheetContent />
      </Sheet>
    )
  }

  const current = detailQuery.data ?? quote
  const isDraft = current.status === "DRAFT"
  const isConfirmed = current.status === "CONFIRMED"

  const priceOf = (id: string) => {
    const p = prices[id]
    return p !== undefined ? p : String((rows.find((r) => r.id === id)?.unit_price ?? "") as string)
  }

  const savePrices = async () => {
    setErr(null)
    const items = Object.entries(prices).map(([id, unit_price]) => ({
      id,
      unit_price: unit_price.trim() === "" ? null : unit_price,
    }))
    if (items.length === 0) return
    try {
      await updateItems.mutateAsync({ id: current.id, items })
      setPrices({})
      itemsQuery.refetch()
    } catch (e) {
      setErr(e instanceof Error ? e.message : t("保存失败"))
    }
  }

  const doSend = async () => {
    setErr(null)
    const toAddrs = recipients
      .split(/[,\n]/)
      .map((s) => s.trim())
      .filter(Boolean)
    try {
      await send.mutateAsync({ id: current.id, toAddrs: toAddrs.length ? toAddrs : undefined })
      detailQuery.refetch()
    } catch (e) {
      setErr(e instanceof Error ? e.message : t("发送失败"))
    }
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-3xl" container={container}>
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <span>{t("报出报价")}</span>
            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground">
              {current.quote_no}
            </span>
          </SheetTitle>
          <SheetDescription>
            {t("由报入单 1:1 生成。加价率按类别配置，未配置按 0%；确认后行锁定不可改。")}
          </SheetDescription>
        </SheetHeader>

        <div className="flex flex-1 flex-col gap-5 overflow-y-auto px-4 py-2">
          <DetailSection title={t("基本信息")}>
            <DetailIdRow label={t("报价单 ID")} value={current.id} labelWidth="w-24" />
            <Descriptions columns={2}>
              <DescriptionItem label={t("编号")} value={current.quote_no} mono />
              <DescriptionItem label={t("状态")} value={STATUS_LABEL[current.status] ?? current.status} />
              <DescriptionItem label={t("楼栋")} value={current.dc} />
              <DescriptionItem label={t("标段")} value={current.pack === "FITOUT" ? "FITOUT" : "主楼"} />
              <DescriptionItem label={t("币种")} value={current.currency} />
              <DescriptionItem label={t("往来单位")} value={current.party_name ?? "—"} />
              {/* 指令单编号可点：跳到指令单台账并按编号搜一次（页面 router-独立，用 <Link>） */}
              <DescriptionItem label={t("指令单编号")}>
                {current.si_no ? (
                  <Link
                    to="/project/pm/si"
                    search={{ search: current.si_no }}
                    className="min-w-0 truncate font-mono text-xs text-primary hover:underline"
                    title={current.si_no}
                  >
                    {current.si_no}
                  </Link>
                ) : (
                  <span className="text-sm">—</span>
                )}
              </DescriptionItem>
              <DescriptionItem label={t("金额")} value={toNumber(current.total_amount)?.toFixed(2) ?? "—"} mono />
              <DescriptionItem label={t("确认人")} value={current.confirmed_by ?? "—"} />
              <DescriptionItem label={t("创建时间")} value={formatDateTime(current.created_time)} />
            </Descriptions>
          </DetailSection>

          <DetailSection title={t("报价行")}>
            {itemsQuery.isError ? (
              <QueryError error={itemsQuery.error} onRetry={() => itemsQuery.refetch()} />
            ) : itemsQuery.isPending ? (
              <p className="py-6 text-center text-sm text-muted-foreground">{t("加载中…")}</p>
            ) : rows.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted-foreground">{t("还没有报价行")}</p>
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <table className="w-full text-sm">
                  <thead className="border-b bg-muted/40 text-left">
                    <tr>
                      {[t("行号"), t("类型"), t("名称"), t("单位"), t("数量"), t("报入价"), t("加价率"), t("报出价"), t("金额")].map(
                        (h) => (
                          <th key={h} className="px-2 py-2 font-medium text-muted-foreground whitespace-nowrap">
                            {h}
                          </th>
                        ),
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.id} className="border-b last:border-0">
                        <td className="px-2 py-2 whitespace-nowrap">{r.line_no}</td>
                        <td className="px-2 py-2 whitespace-nowrap">
                          {r.item_type === "MATERIAL" ? "材料" : r.item_type === "WORK" ? "工作量" : "—"}
                        </td>
                        <td className="px-2 py-2 max-w-[14rem]">
                          <div className="truncate" title={r.name_snapshot}>
                            {r.name_snapshot}
                          </div>
                        </td>
                        <td className="px-2 py-2 whitespace-nowrap">{r.unit ?? "—"}</td>
                        <td className="px-2 py-2 text-end">
                          <Fmt value={r.qty} />
                        </td>
                        <td className="px-2 py-2 text-end">
                          <Fmt value={r.in_price_snapshot} />
                        </td>
                        <td className="px-2 py-2 whitespace-nowrap">
                          <Markup value={r.markup_rate} />
                        </td>
                        <td className="px-2 py-2 text-end">
                          {isDraft ? (
                            <Input
                              className="w-24 text-end tabular-nums"
                              value={priceOf(r.id)}
                              inputMode="decimal"
                              onChange={(e) => setPrices((p) => ({ ...p, [r.id]: e.target.value }))}
                            />
                          ) : (
                            <Fmt value={r.unit_price} />
                          )}
                        </td>
                        <td className="px-2 py-2 text-end">
                          <Fmt value={r.amount} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </DetailSection>

          {err && <p className="text-sm text-destructive">{err}</p>}

          <DetailSection title={t("附件")}>
            <PmAttachments
              testId="quote-out-attachments"
              rows={filesQuery.data ?? []}
              isPending={filesQuery.isPending}
              isError={filesQuery.isError}
              error={filesQuery.error}
              onRetry={() => void filesQuery.refetch()}
              refreshing={filesQuery.isFetching}
              uploadPerm="pm:quote:edit"
              onUpload={(file) => upload.mutate({ id: current.id, file, kind: "ATTACH" })}
              uploading={upload.isPending}
            />
          </DetailSection>
        </div>

        <SheetFooter>
          {isDraft ? (
            <>
              <Can perm="pm:quote:edit" fallback={null}>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={Object.keys(prices).length === 0 || updateItems.isPending}
                  onClick={savePrices}
                >
                  {updateItems.isPending ? <IconLoader2 className="size-4 animate-spin" /> : <IconCheck className="size-4" />}
                  {t("保存改价")}
                </Button>
                <Button
                  size="sm"
                  disabled={confirm.isPending}
                  onClick={() => confirm.mutate(current.id, { onSuccess: () => detailQuery.refetch() })}
                >
                  {confirm.isPending ? <IconLoader2 className="size-4 animate-spin" /> : <IconCheck className="size-4" />}
                  {t("确认")}
                </Button>
              </Can>
            </>
          ) : null}

          {isConfirmed ? (
            <>
              <Input
                className="w-48"
                placeholder={t("收件邮箱（可空=往来单位）")}
                value={recipients}
                onChange={(e) => setRecipients(e.target.value)}
              />
              <Can perm="pm:quote:edit" fallback={null}>
                <Button size="sm" disabled={send.isPending} onClick={doSend}>
                  {send.isPending ? <IconLoader2 className="size-4 animate-spin" /> : <IconSend className="size-4" />}
                  {t("发送")}
                </Button>
              </Can>
            </>
          ) : null}

          <Can perm="pm:quote:export" fallback={null}>
            <Button
              variant="outline"
              size="sm"
              disabled={current.status === "DRAFT"}
              onClick={() => downloadQuote(current.id)}
            >
              <IconDownload className="size-4" />
              {t("导出")}
            </Button>
          </Can>
          <SheetClose render={<Button variant="outline" type="button" />}>{t("关闭")}</SheetClose>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
