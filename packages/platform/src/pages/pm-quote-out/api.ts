/** @file 报出报价单 API
 * 类型 · query key · queryOptions · mutation
 *
 * 接口前缀是 `/api/v1/sys/pm/quote`（插件 `extend = "admin"` 多一层 `/sys`）。
 *
 * 流程：由一张已确认的 IN 单 generate-out（后端生成 QTN 编号 + 加价率）→
 * 逐项改价（PUT items，DRAFT）→ confirm（锁定）→ send（邮件带 xlsx）→ export。
 */
import {
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"

import { api, fetchFile, type PageData } from "../../api-client/client"

/** 雪花 ID 一律字符串，不要 `Number()`（硬纪律 6） */
export type Quote = {
  id: string
  direction: string
  dc: string
  pack: string
  quote_no: string
  in_no: string | null
  si_id: string | null
  party_id: string | null
  status: string
  currency: string
  total_amount: Decimalish
  confirmed_by: string | null
  confirmed_at: string | null
  sent_at: string | null
  remark: string | null
  created_time: string
  updated_time: string | null
}

/** 数量 / 金额的出网形态 */
export type Decimalish = number | string | null

/** 报价行（落库后） */
export type QuoteItem = {
  id: string
  quote_id: string
  line_no: number
  item_type: string | null
  material_id: string | null
  work_item_id: string | null
  code_snapshot: string | null
  name_snapshot: string
  spec_snapshot: string | null
  brand_snapshot: string | null
  unit: string | null
  qty: Decimalish
  unit_price: Decimalish
  amount: Decimalish
  merge_note: string | null
  in_price_snapshot: Decimalish
  markup_rate: Decimalish
  price_changed: boolean
  match_state: string | null
}

export type QuoteListParams = {
  page: number
  size: number
  direction?: string
  dc?: string
  pack?: string
  status?: string
  search?: string
  order_by?: string
  order?: "asc" | "desc"
}

const BASE = "/api/v1/sys/pm/quote"

export const quoteKeys = {
  all: ["pm-quote-out"] as const,
  list: (p: QuoteListParams) => [...quoteKeys.all, p] as const,
  detail: (id: string) => [...quoteKeys.all, "detail", id] as const,
  items: (id: string) => [...quoteKeys.all, "items", id] as const,
}

export function toNumber(value: Decimalish): number | null {
  if (value === null || value === "") return null
  const n = typeof value === "number" ? value : Number(value)
  return Number.isFinite(n) ? n : null
}

function qs(p: QuoteListParams): string {
  const s = new URLSearchParams()
  s.set("page", String(p.page))
  s.set("size", String(p.size))
  if (p.direction) s.set("direction", p.direction)
  if (p.dc) s.set("dc", p.dc)
  if (p.pack) s.set("pack", p.pack)
  if (p.status) s.set("status", p.status)
  if (p.search) s.set("search", p.search)
  if (p.order_by) s.set("order_by", p.order_by)
  if (p.order) s.set("order", p.order)
  return s.toString()
}

export const quotesQuery = (p: QuoteListParams) =>
  queryOptions({
    queryKey: quoteKeys.list(p),
    queryFn: () => api.GET<PageData<Quote>>(`${BASE}?${qs(p)}`),
    placeholderData: (prev) => prev,
  })

export const quoteQuery = (id: string) =>
  queryOptions({
    queryKey: quoteKeys.detail(id),
    queryFn: () => api.GET<Quote>(`${BASE}/${id}`),
    enabled: Boolean(id),
  })

export const quoteItemsQuery = (id: string) =>
  queryOptions({
    queryKey: quoteKeys.items(id),
    queryFn: () => api.GET<QuoteItem[]>(`${BASE}/${id}/items`),
    enabled: Boolean(id),
  })

function useInvalidate() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: quoteKeys.all })
}

/** 由一张 IN 单生成 OUT（1:1 + 加价率） */
export function useGenerateOut() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (inId: string) => api.POST<Quote>(`${BASE}/${inId}/generate-out`),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

/** 逐项改价（DRAFT 阶段）。body: [{ id, unit_price, qty }] */
export function useUpdateQuoteItems() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({
      id,
      items,
    }: {
      id: string
      items: { id: string; unit_price: string | null; qty?: string | null }[]
    }) => api.PUT<Quote>(`${BASE}/${id}/items`, { body: { items } }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

/** 确认（锁定行）。OUT 确认无需 body */
export function useConfirmOut() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (id: string) => api.POST<Quote>(`${BASE}/${id}/confirm`, { body: {} }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

/** 发送（邮件带 xlsx 附件） */
export function useSendQuote() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, toAddrs, ccAddrs }: { id: string; toAddrs?: string[]; ccAddrs?: string[] }) =>
      api.POST<Quote>(`${BASE}/${id}/send`, { body: { to_addrs: toAddrs, cc_addrs: ccAddrs } }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

/** 删除（逻辑删除） */
export function useDeleteQuotes() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (pks: string[]) => api.DELETE(BASE, { body: { pks } }),
    onSuccess: invalidate,
  })
}

/** 导出 xlsx（Materials / Works 两个 sheet，报出价），直接下载 */
export async function downloadQuote(id: string): Promise<void> {
  const { buffer, filename } = await fetchFile(`${BASE}/${id}/export`)
  const blob = new Blob([buffer], {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  })
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = filename ?? `quote.xlsx`
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
