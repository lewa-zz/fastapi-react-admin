/*报出报价单详情抽屉：行列表（报入价 / 加价率 / 报出价 各分材料·人工两列 + 综合报出价）
 * + 加行 / 改行 / 删行 + 逐项改价（DRAFT）+ 确认 + 发送 + 导出
 *
 * 明细行的编辑入口判据和后端一致：**只拦 `SENT`**（`DRAFT` / `CONFIRMED` 都放行）。
 * 抽屉里其实有两条改价的路，刻意的：
 * - 底部「保存改价」是**批量**改价（`PUT /quote/{pk}/items`）：一屏把整单的
 *   材料价 / 人工价扫一遍，每行两个输入框、综合价跟着现算；
 * - 行内「编辑」是**单行**全字段（名称 / 规格 / 单位 / 数量 / 两列价），
 *   走 `PUT /quote/{pk}/items/{item_pk}`，改价会写价格历史并标 `price_changed`。
 *
 * 🔴 两条路都**只发 `material_unit_price` / `labor_unit_price`**：后端
 * （`quote_out_service.update_items` / `quote_service.update_item`）按两列之和
 * 重算 `unit_price` 与 `amount`，前端传综合价会被直接覆盖 —— 旧版本发的就是
 * `unit_price`，表现是「保存成功、价格没变」。
 */
import * as React from "react"
import { useTranslation } from "react-i18next"
import { Link } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import {
  IconCheck,
  IconDownload,
  IconLoader2,
  IconPencil,
  IconPlus,
  IconSend,
  IconTrash,
} from "@tabler/icons-react"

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
import { Tooltip, TooltipContent, TooltipTrigger } from "@admin/ui/components/tooltip"

import { Can } from "../../auth/can"
import { usePerm } from "../../auth/use-perm"
import { ConfirmDialog } from "../../shell/confirm-dialog"
import { useTabPortalContainer } from "../../shell/tab-outlet"
import { EmptyCell } from "../_shared/cells"
import { DetailIdRow, DetailSection } from "../_shared/detail-sheet"
import { CombinedPrice, PricePair } from "../pm-shared/quote-item-cells"
import { AddQuoteItemDialog, EditQuoteItemDialog } from "../pm-shared/quote-item-dialogs"
import {
  combinedPriceText,
  decimalText,
  editedOrOriginal,
  pricePatch,
  sumAmount,
} from "../pm-shared/quote-item-types"
import { PmAttachments } from "../pm-si/attachments"
import {
  downloadQuote,
  quoteFilesQuery,
  quoteItemsQuery,
  quoteQuery,
  toNumber,
  useAddQuoteItem,
  useConfirmOut,
  useDeleteQuoteItems,
  useSendQuote,
  useUpdateQuoteItem,
  useUpdateQuoteItems,
  useUploadQuoteFile,
  type Quote,
  type QuoteItem,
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

/** 明细行的编辑入口：`DRAFT` / `CONFIRMED` 可改，`SENT`（及归档）不给 */
function isItemsEditable(status: string) {
  return status === "DRAFT" || status === "CONFIRMED"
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
  const { can } = usePerm()
  const detailQuery = useQuery(quoteQuery(quote?.id ?? ""))
  const itemsQuery = useQuery(quoteItemsQuery(quote?.id ?? ""))
  const filesQuery = useQuery(quoteFilesQuery(quote?.id ?? ""))
  const updateItems = useUpdateQuoteItems()
  const addItem = useAddQuoteItem()
  const updateItem = useUpdateQuoteItem()
  const deleteItems = useDeleteQuoteItems()
  const confirm = useConfirmOut()
  const send = useSendQuote()
  const upload = useUploadQuoteFile()

  /**
   * 逐项改价的草稿：按行 id 记**两列价各自**的输入值。
   *
   * 空输入框 = **不改**（这两列是 Decimal，空串发过去会 422），所以现算的综合价也按
   * 「空 = 用原值」算 —— 否则表格显示「材料空白 + 人工 100 = 100」，保存后却是 130。
   */
  const [prices, setPrices] = React.useState<Record<string, { material?: string; labor?: string }>>({})
  const [recipients, setRecipients] = React.useState("")
  const [err, setErr] = React.useState<string | null>(null)
  const [addOpen, setAddOpen] = React.useState(false)
  const [editing, setEditing] = React.useState<QuoteItem | null>(null)
  const [deleting, setDeleting] = React.useState<QuoteItem | null>(null)
  const [deleteErr, setDeleteErr] = React.useState<string | null>(null)

  const rows = itemsQuery.data ?? []

  React.useEffect(() => {
    setErr(null)
    setPrices({})
    setRecipients("")
    setAddOpen(false)
    setEditing(null)
    setDeleting(null)
    setDeleteErr(null)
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
  const canEditItems = can("pm:quote:edit") && isItemsEditable(current.status)
  const total = sumAmount(rows)

  /**
   * 报出价某一列在表格里的当前值（输入框回显）：改过就用草稿，否则用后端的值。
   * ⚠️ 空草稿要原样回显成空，**不能**在这里回落到原值 —— 否则用户删字时会被立刻填回去。
   * 「空 = 不改」的回落只在算综合价时做（`editedOrOriginal`）。
   */
  const priceText = (row: QuoteItem, column: "material" | "labor") => {
    const edited = prices[row.id]?.[column]
    if (edited !== undefined) return edited
    return decimalText(column === "material" ? row.material_unit_price : row.labor_unit_price)
  }

  /** 综合报出价 = 材料 + 人工（四位小数对齐表格里其它数字），和保存后的后端结果同口径 */
  const liveCombined = (row: QuoteItem) =>
    combinedPriceText(
      editedOrOriginal(prices[row.id]?.material, row.material_unit_price),
      editedOrOriginal(prices[row.id]?.labor, row.labor_unit_price),
      4,
    )

  const savePrices = async () => {
    setErr(null)
    // 每行只发真的改过的列（`pricePatch` 里定的口径：空 = 不改、归一后同值 = 不发），
    // 按 rows 的顺序发，人眼对得上行号
    const items = rows
      .map((row) => {
        const edit = prices[row.id]
        if (!edit) return null
        const diff = pricePatch(
          { material: edit.material ?? "", labor: edit.labor ?? "" },
          { material: row.material_unit_price, labor: row.labor_unit_price },
        )
        return Object.keys(diff).length > 0 ? { id: row.id, ...diff } : null
      })
      .filter((item) => item !== null)
    if (items.length === 0) {
      setPrices({})
      return
    }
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
      <SheetContent side="right" className="data-[side=right]:sm:max-w-4xl" container={container}>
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

        <div className="flex flex-1 flex-col gap-5 overflow-y-auto overflow-x-hidden px-4 py-2" data-testid="quote-out-detail">
          <DetailSection title={t("基本信息")}>
            <DetailIdRow label={t("报价单 ID")} value={current.id} labelWidth="w-24" />
            <Descriptions columns={2}>
              <DescriptionItem label={t("编号")} value={current.quote_no} mono />
              <DescriptionItem label={t("状态")} value={t(STATUS_LABEL[current.status] ?? current.status)} />
              <DescriptionItem label={t("楼栋")} value={current.dc} />
              <DescriptionItem label={t("标段")} value={current.pack === "FITOUT" ? "FITOUT" : t("主楼")} />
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
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs text-muted-foreground" data-testid="quote-out-items-summary">
                {itemsQuery.isSuccess
                  ? t("共 {{n}} 行 · 合计 {{total}}", { n: rows.length, total: total.toFixed(2) })
                  : null}
                {current.status === "SENT" ? ` · ${t("已发送，明细行已锁定")}` : null}
              </span>
              {canEditItems ? (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setAddOpen(true)}
                  data-testid="quote-item-add"
                >
                  <IconPlus className="size-4" />
                  {t("加行")}
                </Button>
              ) : null}
            </div>

            {itemsQuery.isError ? (
              <QueryError error={itemsQuery.error} onRetry={() => void itemsQuery.refetch()} />
            ) : itemsQuery.isPending ? (
              <p className="py-6 text-center text-sm text-muted-foreground">{t("加载中…")}</p>
            ) : rows.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted-foreground">
                {canEditItems ? t("还没有报价行，点「加行」补一条") : t("还没有报价行")}
              </p>
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <table className="w-full text-sm">
                  <thead className="border-b bg-muted/40 text-left">
                    <tr>
                      {[
                        t("行号"),
                        t("类型"),
                        t("名称"),
                        t("单位"),
                        t("数量"),
                        t("报入价"),
                        t("加价率"),
                        t("报出价"),
                        t("综合报出价"),
                        t("金额"),
                      ].map(
                        (h) => (
                          <th key={h} className="px-2 py-2 font-medium text-muted-foreground whitespace-nowrap">
                            {h}
                          </th>
                        ),
                      )}
                      {canEditItems ? (
                        <th className="sticky right-0 z-20 bg-[color-mix(in_oklab,var(--muted)_40%,var(--popover))] px-2 py-2 text-end font-medium text-muted-foreground whitespace-nowrap shadow-[inset_1px_0_0_var(--border)]">
                          {t("操作")}
                        </th>
                      ) : null}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.id} className="border-b last:border-0">
                        <td className="px-2 py-2 whitespace-nowrap tabular-nums">{r.line_no}</td>
                        <td className="px-2 py-2 whitespace-nowrap">
                          {r.item_type === "MATERIAL" ? t("材料") : r.item_type === "WORK" ? t("工作量") : "—"}
                        </td>
                        <td className="px-2 py-2 max-w-[13rem]">
                          <div className="truncate" title={r.name_snapshot}>
                            {r.name_snapshot || "—"}
                          </div>
                          {/* 规格收在名称下面一行，不再单独占一列（这张表已经有十列） */}
                          {r.spec_snapshot ? (
                            <div className="truncate text-xs text-muted-foreground" title={r.spec_snapshot}>
                              {r.spec_snapshot}
                            </div>
                          ) : null}
                        </td>
                        <td className="px-2 py-2 whitespace-nowrap">{r.unit || "—"}</td>
                        <td className="px-2 py-2 text-end">
                          <Fmt value={r.qty} />
                        </td>
                        {/* 报入价 / 加价率 / 报出价 都拆成两列（材料 在上、人工 在下），
                            综合报出价单独一列加粗 —— 三列数字会把这张十列的表挤成横向滚动 */}
                        <td className="px-2 py-2 text-end">
                          <PricePair material={r.in_price_snapshot} labor={r.labor_in_price_snapshot} />
                        </td>
                        <td className="px-2 py-2 text-end">
                          <PricePair material={r.markup_rate} labor={r.labor_markup_rate} format="percent" />
                        </td>
                        <td className="px-2 py-2 text-end">
                          {isDraft ? (
                            <div className="flex flex-col items-end gap-1">
                              {(
                                [
                                  ["material", t("材料"), r.line_no],
                                  ["labor", t("人工"), r.line_no],
                                ] as const
                              ).map(([column, label, lineNo]) => (
                                <div key={column} className="flex items-center gap-1 whitespace-nowrap">
                                  <span className="text-xs text-muted-foreground">{label}</span>
                                  <Input
                                    className="h-7 w-24 text-end tabular-nums"
                                    value={priceText(r, column)}
                                    inputMode="decimal"
                                    aria-label={`${t("报出价")} · ${label}`}
                                    onChange={(e) =>
                                      setPrices((p) => ({
                                        ...p,
                                        [r.id]: { ...p[r.id], [column]: e.target.value },
                                      }))
                                    }
                                    data-testid={`quote-out-price-${column}-${lineNo}`}
                                  />
                                </div>
                              ))}
                            </div>
                          ) : (
                            <PricePair material={r.material_unit_price} labor={r.labor_unit_price} />
                          )}
                        </td>
                        <td className="px-2 py-2 text-end">
                          {/* 没动过的行照抄后端算的综合价，动过的才现算（两者口径一样，但后端是权威） */}
                          <CombinedPrice
                            value={isDraft && prices[r.id] ? liveCombined(r) : r.unit_price}
                          />
                        </td>
                        <td className="px-2 py-2 text-end">
                          <Fmt value={r.amount} />
                        </td>
                        {canEditItems ? (
                          <td className="sticky right-0 z-[1] bg-popover px-2 py-1 whitespace-nowrap shadow-[inset_1px_0_0_var(--border)]">
                            <div className="flex items-center justify-end gap-1">
                              <Tooltip>
                                <TooltipTrigger
                                  render={
                                    <Button
                                      size="icon-sm"
                                      variant="ghost"
                                      aria-label={t("编辑")}
                                      data-testid={`quote-item-edit-${r.line_no}`}
                                      onClick={() => setEditing(r)}
                                    />
                                  }
                                >
                                  <IconPencil className="size-4" />
                                </TooltipTrigger>
                                <TooltipContent>{t("编辑")}</TooltipContent>
                              </Tooltip>
                              <Tooltip>
                                <TooltipTrigger
                                  render={
                                    <Button
                                      size="icon-sm"
                                      variant="ghost"
                                      aria-label={t("删除")}
                                      data-testid={`quote-item-delete-${r.line_no}`}
                                      onClick={() => {
                                        setDeleteErr(null)
                                        setDeleting(r)
                                      }}
                                    />
                                  }
                                >
                                  <IconTrash className="size-4 text-destructive" />
                                </TooltipTrigger>
                                <TooltipContent>{t("删除")}</TooltipContent>
                              </Tooltip>
                            </div>
                          </td>
                        ) : null}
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

        <AddQuoteItemDialog
          open={addOpen}
          onOpenChange={setAddOpen}
          onSubmit={(body) => addItem.mutateAsync({ id: current.id, body })}
        />

        <EditQuoteItemDialog
          open={editing !== null}
          onOpenChange={(o) => {
            if (!o) setEditing(null)
          }}
          item={editing}
          priceHint={t("改材料价 / 人工价都会写价格历史，并把这一行标成「已改价」")}
          onSubmit={async (body) => {
            if (!editing) return
            await updateItem.mutateAsync({ id: current.id, itemId: editing.id, body })
          }}
        />

        <ConfirmDialog
          open={deleting !== null}
          onOpenChange={(o) => {
            if (!o) {
              setDeleting(null)
              setDeleteErr(null)
            }
          }}
          title={t("删除报价行")}
          description={
            deleting
              ? t("删除第 {{no}} 行「{{name}}」？行号会重排，合计跟着变。", {
                  no: deleting.line_no,
                  name: deleting.name_snapshot,
                })
              : undefined
          }
          error={deleteErr}
          destructive
          pending={deleteItems.isPending}
          onConfirm={async () => {
            if (!deleting) return
            setDeleteErr(null)
            try {
              await deleteItems.mutateAsync({ id: current.id, pks: [deleting.id] })
              setDeleting(null)
            } catch (e) {
              setDeleteErr(e instanceof Error ? e.message : t("删除失败"))
            }
          }}
        />
      </SheetContent>
    </Sheet>
  )
}

/**
 * 抽取锚点 —— **永不调用**，只为让抽取器看见字面量。
 *
 * 本文件的这些标签表 —— `STATUS_LABEL` 与明细行的类型、标段 —— 值都是中文原文，
 * 渲染处用 `t(常量[x])` 翻（同 `_shared/status.tsx` 的 `STATUS_META`）。
 * 但抽取器与 `i18n:check` 只认**字符串字面量**，静态分析看不进 `t(变量)`，
 * 所以在这里再列一遍。加新文案时记得同步，否则 `pnpm i18n:check` 不会提醒漏翻。
 */
export function _i18nExtractionAnchors(t: (k: string) => string) {
  return [t("草稿"), t("已确认"), t("已发送"), t("已归档"), t("主楼"), t("材料"), t("工作量")]
}
