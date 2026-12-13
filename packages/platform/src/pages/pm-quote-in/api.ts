/** @file 报入报价单 API
 * 类型 · query key · queryOptions · mutation
 *
 * 接口前缀是 `/api/v1/sys/pm/quote`（插件 `extend = "admin"` 多一层 `/sys`）。
 *
 * 流程：创建（后端生成 quote_no，QIN 序列）→ 上传 parse（只出预览、零副作用）→
 * confirm（写行 + 改材料价 + 写价格历史）。「不确认不写库」。
 */
import {
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"

import { api, fetchFile, uploadFile, type PageData } from "../../api-client/client"
import type { AddQuoteItemBody, UpdateQuoteItemBody } from "../pm-shared/quote-item-types"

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
  /** 指令单编号（`si_id → pm_si.si_no`，后端冗余下发，可空） */
  si_no: string | null
  /** 指令单标题（`si_id → pm_si.title`，后端冗余下发，可空） */
  si_title: string | null
  /** 往来单位名称（`party_id → pm_party.name`，可空） */
  party_name: string | null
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

/** 报价单附件行（`sys_pm_quote_file`） */
export type QuoteFile = {
  id: string
  quote_id: string
  file_id: string
  kind: string
  name: string
  created_time: string
}

/** 数量 / 金额的出网形态（同材料页的 `Decimalish` 口径） */
export type Decimalish = number | string | null

/** 报价行（解析预览返回 + 确认请求回传同一份） */
export type QuoteLine = {
  line_no: number | null
  row_no: number
  item_type: string | null
  name: string | null
  spec: string | null
  brand: string | null
  unit: string | null
  qty: Decimalish
  unit_price: Decimalish
  amount: Decimalish
  remark: string | null
  delivery: string | null
  material_id: string | null
  work_item_id: string | null
  match_state: string | null
  price_changed: boolean
  merge_note: string | null
  /** 匹配材料的当前报入价（原价 vs 新价用，不落库） */
  material_in_price: Decimalish
}

/** 解析预览（parse 的响应体） */
export type ParsePreview = {
  currency: string
  title: string | null
  warnings: string[]
  skipped_rows: number
  lines: QuoteLine[]
}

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
  /** 材料单价（可空；后端在材料行留空时回落材料报入价） */
  material_unit_price: Decimalish
  /** 人工单价（可空） */
  labor_unit_price: Decimalish
  /** 综合单价 = 材料 + 人工，**后端算的下发值**，前端只读 */
  unit_price: Decimalish
  amount: Decimalish
  merge_note: string | null
  in_price_snapshot: Decimalish
  price_changed: boolean
  match_state: string | null
}

export type QuoteBody = {
  direction: string
  dc: string
  pack: string
  in_no: string | null
  si_id: string | null
  party_id: string | null
  remark: string | null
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
  all: ["pm-quote"] as const,
  list: (p: QuoteListParams) => [...quoteKeys.all, p] as const,
  detail: (id: string) => [...quoteKeys.all, "detail", id] as const,
  items: (id: string) => [...quoteKeys.all, "items", id] as const,
  files: (id: string) => [...quoteKeys.all, "files", id] as const,
}

/** `12.5000` / `12.5` / `null` → `12.5` / `12.5` / `null`；不是数字就当没有 */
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

/** 附件列表（`sys_pm_quote_file`；指令单那套是 `/sys/pm/si/{id}/files`，结构一致） */
export const quoteFilesQuery = (id: string) =>
  queryOptions({
    queryKey: quoteKeys.files(id),
    queryFn: () => api.GET<QuoteFile[]>(`${BASE}/${id}/files`),
    enabled: Boolean(id),
  })

function useInvalidate() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: quoteKeys.all })
}

export function useCreateQuote() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: QuoteBody) => api.POST<Quote>(BASE, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useUpdateQuote() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Partial<QuoteBody> }) =>
      api.PUT(BASE + `/${id}`, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useDeleteQuotes() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (pks: string[]) => api.DELETE(BASE, { body: { pks } }),
    onSuccess: invalidate,
  })
}

/** 上传并解析（零副作用）。multipart 上传，返回预览 */
export function useParseQuote() {
  return useMutation({
    mutationFn: ({ id, file }: { id: string; file: File }) =>
      uploadFile<ParsePreview>(`${BASE}/${id}/parse`, file),
    meta: { suppressErrorToast: true },
  })
}

/** 上传附件（multipart，`kind` 默认 ATTACH） */
export function useUploadQuoteFile() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, file, kind }: { id: string; file: File; kind?: string }) =>
      uploadFile<QuoteFile>(
        `${BASE}/${id}/files?kind=${encodeURIComponent(kind ?? "ATTACH")}`,
        file,
      ),
    onSuccess: invalidate,
  })
}

/** 确认落库（写行 + 改材料价 + 写价格历史） */
export function useConfirmQuote() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, currency, lines }: { id: string; currency: string; lines: QuoteLine[] }) =>
      api.POST<Quote>(`${BASE}/${id}/confirm`, { body: { currency, lines } }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

/**
 * 明细行增删改之后要重取的东西：**行列表 + 详情**。
 *
 * 详情上挂着 `total_amount`（后端 `_recalc_items` 每次都会重算），
 * 列表页也显示合计 —— 所以一次 invalidate 到 `quoteKeys.all`
 * （它是 list / detail / items / files 的公共前缀，`files` 顺手重取一次没有害处）。
 * 只失效 `items` 的话，抽屉头部的合计会停在改之前的数。
 */
function useInvalidateItems() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: quoteKeys.all })
}

/** 加一行（`DRAFT` / `CONFIRMED` 可用；`SENT` 后端 400，前端也不给入口） */
export function useAddQuoteItem() {
  const invalidate = useInvalidateItems()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: AddQuoteItemBody }) =>
      api.POST<QuoteItem>(`${BASE}/${id}/items`, { body }),
    onSuccess: invalidate,
    // 弹窗里内联显示后端原因（「材料不存在」「已发送后锁定」），全局 toast 是重复噪音
    meta: { suppressErrorToast: true },
  })
}

/** 改一行（部分更新：`null` = 不改，清空可选字段要发空串） */
export function useUpdateQuoteItem() {
  const invalidate = useInvalidateItems()
  return useMutation({
    mutationFn: ({ id, itemId, body }: { id: string; itemId: string; body: UpdateQuoteItemBody }) =>
      api.PUT<QuoteItem>(`${BASE}/${id}/items/${itemId}`, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

/** 删行（软删；`pks` 是行 id 数组 —— 雪花 ID 一律字符串，硬纪律 6） */
export function useDeleteQuoteItems() {
  const invalidate = useInvalidateItems()
  return useMutation({
    mutationFn: ({ id, pks }: { id: string; pks: string[] }) =>
      api.DELETE(`${BASE}/${id}/items`, { body: { pks } }),
    onSuccess: invalidate,
  })
}

/** 导出 xlsx（Materials / Works 两个 sheet），直接下载 */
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
