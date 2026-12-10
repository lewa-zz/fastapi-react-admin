/*报价单详情抽屉：基本信息 + 上传解析预览（四态标色）+ 逐行确认 + 确认落库 + 导出*/
import * as React from "react"
import { useTranslation } from "react-i18next"
import { Link } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import {
  IconCheck,
  IconDownload,
  IconLoader2,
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
  useConfirmQuote,
  useParseQuote,
  useUploadQuoteFile,
  type Quote,
  type QuoteLine,
} from "./api"

const STATUS_LABEL: Record<string, string> = {
  DRAFT: "草稿",
  CONFIRMED: "已确认",
  SENT: "已发送",
  CLOSED: "已归档",
}

/** 四态 → 色 */
const MATCH_TONE: Record<string, string> = {
  MATCHED: "text-emerald-600",
  PRICE_UPDATE: "text-blue-600",
  PRICE_CONFLICT: "text-red-600",
  NO_MATERIAL: "text-amber-600",
}

const MATCH_LABEL: Record<string, string> = {
  MATCHED: "一致",
  PRICE_UPDATE: "补价",
  PRICE_CONFLICT: "价格冲突",
  NO_MATERIAL: "待确认材料",
}

function Fmt({ value }: { value: number | string | null }) {
  const n = toNumber(value)
  if (n === null) return <EmptyCell />
  return <span className="tabular-nums">{n.toFixed(4)}</span>
}

function PreviewTable({
  lines,
  onToggleChanged,
}: {
  lines: QuoteLine[]
  onToggleChanged: (idx: number) => void
}) {
  const { t } = useTranslation()
  if (lines.length === 0) {
    return <p className="py-6 text-center text-sm text-muted-foreground">{t("没有解析出数据行")}</p>
  }
  return (
    <div className="overflow-x-auto rounded-md border">
      <table className="w-full text-sm">
        <thead className="border-b bg-muted/40 text-left">
          <tr>
            {[t("序号"), t("类型"), t("名称"), t("规格"), t("品牌"), t("单位"), t("数量"), t("单价"), t("金额"), t("匹配")].map(
              (h) => (
                <th key={h} className="px-2 py-2 font-medium text-muted-foreground whitespace-nowrap">
                  {h}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody>
          {lines.map((l, i) => (
            <tr key={`${l.row_no}-${i}`} className="border-b last:border-0 align-top">
              <td className="px-2 py-2 whitespace-nowrap">{l.line_no ?? "—"}</td>
              <td className="px-2 py-2 whitespace-nowrap">
                {l.item_type === "MATERIAL" ? "材料" : l.item_type === "WORK" ? "工作量" : t("待确认")}
              </td>
              <td className="px-2 py-2 max-w-[14rem]">
                <div className="truncate" title={l.name ?? undefined}>
                  {l.name ?? "—"}
                </div>
                {l.merge_note ? <div className="text-xs text-muted-foreground">{l.merge_note}</div> : null}
              </td>
              <td className="px-2 py-2 max-w-[12rem]">
                <div className="truncate" title={l.spec ?? undefined}>
                  {l.spec ?? "—"}
                </div>
              </td>
              <td className="px-2 py-2 whitespace-nowrap">{l.brand ?? "—"}</td>
              <td className="px-2 py-2 whitespace-nowrap">{l.unit ?? "—"}</td>
              <td className="px-2 py-2 text-end">
                <Fmt value={l.qty} />
              </td>
              <td className="px-2 py-2 text-end">
                <Fmt value={l.unit_price} />
              </td>
              <td className="px-2 py-2 text-end">
                <Fmt value={l.amount} />
              </td>
              <td className="px-2 py-2 whitespace-nowrap">
                {l.match_state ? (
                  <span className={`font-medium ${MATCH_TONE[l.match_state] ?? "text-muted-foreground"}`}>
                    {MATCH_LABEL[l.match_state] ?? l.match_state}
                  </span>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
                {l.match_state === "PRICE_CONFLICT" ? (
                  <label className="ml-2 inline-flex items-center gap-1 text-xs">
                    <input
                      type="checkbox"
                      checked={l.price_changed}
                      onChange={() => onToggleChanged(i)}
                      className="size-3"
                    />
                    {t("采用新价")}
                  </label>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ItemTable({ id }: { id: string }) {
  const { t } = useTranslation()
  const itemsQuery = useQuery(quoteItemsQuery(id))
  const rows = itemsQuery.data ?? []
  if (itemsQuery.isError) return <QueryError error={itemsQuery.error} onRetry={() => itemsQuery.refetch()} />
  if (itemsQuery.isPending) return <p className="py-6 text-center text-sm text-muted-foreground">{t("加载中…")}</p>
  if (rows.length === 0) return <p className="py-6 text-center text-sm text-muted-foreground">{t("还没有报价行")}</p>
  return (
    <div className="overflow-x-auto rounded-md border">
      <table className="w-full text-sm">
        <thead className="border-b bg-muted/40 text-left">
          <tr>
            {[t("行号"), t("类型"), t("名称"), t("单位"), t("数量"), t("单价"), t("金额"), t("匹配")].map((h) => (
              <th key={h} className="px-2 py-2 font-medium text-muted-foreground whitespace-nowrap">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-b last:border-0">
              <td className="px-2 py-2 whitespace-nowrap">{r.line_no}</td>
              <td className="px-2 py-2 whitespace-nowrap">
                {r.item_type === "MATERIAL" ? "材料" : r.item_type === "WORK" ? "工作量" : t("待确认")}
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
                <Fmt value={r.unit_price} />
              </td>
              <td className="px-2 py-2 text-end">
                <Fmt value={r.amount} />
              </td>
              <td className="px-2 py-2 whitespace-nowrap">
                {r.match_state ? (
                  <span className={`font-medium ${MATCH_TONE[r.match_state] ?? "text-muted-foreground"}`}>
                    {MATCH_LABEL[r.match_state] ?? r.match_state}
                  </span>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function QuoteDetailSheet({
  open,
  onOpenChange,
  quote,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  quote: Quote | null
}) {
  const { t } = useTranslation()
  // 抽屉里能跳到指令单：portal 挂进本 tab 的根节点，切走时跟着一起隐藏
  // （否则那个 sheet 挂在 body 下，会压在新打开的那一页上 —— 见 shell 分册）
  const container = useTabPortalContainer()
  const detailQuery = useQuery(quoteQuery(quote?.id ?? ""))
  const filesQuery = useQuery(quoteFilesQuery(quote?.id ?? ""))
  const parse = useParseQuote()
  const confirm = useConfirmQuote()
  const upload = useUploadQuoteFile()
  const fileInputRef = React.useRef<HTMLInputElement>(null)
  const [preview, setPreview] = React.useState<{ currency: string; lines: QuoteLine[]; warnings: string[] } | null>(null)
  const [parseErr, setParseErr] = React.useState<string | null>(null)

  // 换单时清掉上一次的预览
  React.useEffect(() => {
    setPreview(null)
    setParseErr(null)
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

  const onPickFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ""
    if (!file) return
    setParseErr(null)
    parse.mutate(
      { id: current.id, file },
      {
        onSuccess: (p) =>
          setPreview({ currency: p.currency, lines: p.lines, warnings: p.warnings ?? [] }),
        onError: (err) => setParseErr(err instanceof Error ? err.message : t("解析失败")),
      },
    )
  }

  const toggleChanged = (idx: number) => {
    setPreview((prev) => {
      if (!prev) return prev
      const lines = prev.lines.map((l, i) => (i === idx ? { ...l, price_changed: !l.price_changed } : l))
      return { ...prev, lines }
    })
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-3xl" container={container}>
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <span>{t("报入报价")}</span>
            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground">
              {current.quote_no}
            </span>
          </SheetTitle>
          <SheetDescription>{t("上传报价单文件解析 → 预览确认 → 落库。确认后才会改材料价并写入价格历史。")}</SheetDescription>
        </SheetHeader>

        <div className="flex flex-1 flex-col gap-5 overflow-y-auto px-4 py-2" data-testid="quote-detail">
          <DetailSection title={t("基本信息")}>
            <DetailIdRow label={t("报价单 ID")} value={current.id} labelWidth="w-24" />
            <Descriptions columns={2}>
              <DescriptionItem label={t("编号")} value={current.quote_no} mono />
              <DescriptionItem label={t("状态")} value={STATUS_LABEL[current.status] ?? current.status} />
              <DescriptionItem label={t("楼栋")} value={current.dc} />
              <DescriptionItem label={t("标段")} value={current.pack === "FITOUT" ? "FITOUT" : "主楼"} />
              <DescriptionItem label={t("币种")} value={current.currency} />
              <DescriptionItem label={t("对方编号")} value={current.in_no ?? "—"} />
              <DescriptionItem label={t("往来单位")} value={current.party_name ?? "—"} />
              {/* 指令单编号可点：跳到指令单台账并按编号搜一次（页面 router-独立，
                  所以用 <Link> 不用 useNavigate） */}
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
              <DescriptionItem label={t("确认时间")} value={current.confirmed_at ? formatDateTime(current.confirmed_at) : "—"} />
              <DescriptionItem label={t("创建时间")} value={formatDateTime(current.created_time)} />
            </Descriptions>
          </DetailSection>

          {isDraft ? (
            <DetailSection title={t("上传解析（不确认不写库）")}>
              <div className="mb-2 flex justify-end gap-2">
                <Can perm="pm:quote:add" fallback={null}>
                  <input ref={fileInputRef} type="file" className="hidden" accept=".xlsx,.pdf" onChange={onPickFile} />
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={parse.isPending}
                    onClick={() => fileInputRef.current?.click()}
                  >
                    {parse.isPending ? <IconLoader2 className="size-4 animate-spin" /> : <IconUpload className="size-4" />}
                    {t("上传文件")}
                  </Button>
                </Can>
                <Can perm="pm:quote:edit" fallback={null}>
                  <Button
                    size="sm"
                    disabled={!preview || preview.lines.length === 0 || confirm.isPending}
                    onClick={() =>
                      confirm.mutate(
                        { id: current.id, currency: preview?.currency ?? current.currency, lines: preview?.lines ?? [] },
                        {
                          onSuccess: () => {
                            setPreview(null)
                            detailQuery.refetch()
                          },
                        },
                      )
                    }
                  >
                    {confirm.isPending ? <IconLoader2 className="size-4 animate-spin" /> : <IconCheck className="size-4" />}
                    {t("确认落库")}
                  </Button>
                </Can>
              </div>

              {parseErr ? <p className="text-sm text-destructive">{parseErr}</p> : null}
              {preview?.warnings.length ? (
                <ul className="mb-2 space-y-0.5 text-xs text-amber-600">
                  {preview.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              ) : null}
              {preview ? <PreviewTable lines={preview.lines} onToggleChanged={toggleChanged} /> : null}
            </DetailSection>
          ) : (
            <DetailSection title={t("报价行")}>
              <ItemTable id={current.id} />
            </DetailSection>
          )}

          <DetailSection title={t("附件")}>
            <PmAttachments
              testId="quote-attachments"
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
          <Can perm="pm:quote:export" fallback={null}>
            <Button
              variant="outline"
              size="sm"
              disabled={!isDraft && current.status !== "CONFIRMED"}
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
