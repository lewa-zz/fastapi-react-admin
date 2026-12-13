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
  /** 材料单价 = 材料**报出价**（生成时报入价 × 材料加价率，可手改） */
  material_unit_price: Decimalish
  /** 人工单价 = 人工**报出价**（人工报入价 × 人工加价率，可手改） */
  labor_unit_price: Decimalish
  /** 综合单价 = 材料 + 人工，**后端算的下发值**，前端只读 */
  unit_price: Decimalish
  amount: Decimalish
  merge_note: string | null
  /** 生成那一刻的**材料**报入价（`pm_quote_item.unit_price` 的源） */
  in_price_snapshot: Decimalish
  /** 生成那一刻的**人工**报入价 */
  labor_in_price_snapshot: Decimalish
  /** 材料加价率（%，空 = 未配置 → 按 0% 生成） */
  markup_rate: Decimalish
  /** 人工加价率（%，空 = 未配置） */
  labor_markup_rate: Decimalish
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
  files: (id: string) => [...quoteKeys.all, "files", id] as const,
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

/** 附件列表（`sys_pm_quote_file`；报入那页用的是同一组接口） */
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

/** 由一张 IN 单生成 OUT（1:1 + 加价率） */
export function useGenerateOut() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (inId: string) => api.POST<Quote>(`${BASE}/${inId}/generate-out`),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

/**
 * 逐项改价（DRAFT 阶段）。
 *
 * 🔴 body 只带两列价（+ 可选 qty）：后端 `quote_out_service.update_items` 会
 * **忽略** 传上来的 `unit_price`，自己按 `material + labor` 重算 —— 所以发
 * 综合价等于白发（旧版本发的就是它，改价看起来「保存成功但价格没变」）。
 */
export function useUpdateQuoteItems() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({
      id,
      items,
    }: {
      id: string
      items: {
        id: string
        material_unit_price?: string | null
        labor_unit_price?: string | null
        qty?: string | null
      }[]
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

/**
 * 明细行增删改之后要重取的东西：**行列表 + 详情**。
 *
 * 详情的 `total_amount` 由后端 `_recalc_items` 每次重算，列表页也显示合计 ——
 * 所以一次 invalidate 到 `quoteKeys.all`（list / detail / items / files 的公共前缀）。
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
    meta: { suppressErrorToast: true },
  })
}

/**
 * 改一行。
 *
 * ⚠️ 报出单这一路上，**改了 `material_unit_price` / `labor_unit_price` 任何一列都会写
 * `pm_price_history` 并把行标成 `price_changed`**（后端 `quote_service.update_item`）——
 * 所以调用方只该发真的变了的字段，别全量回传（见 `quote-item-types.ts` 的差量说明）。
 * 综合价 `unit_price` 不在 body 里：后端按两列之和重算并覆盖。
 */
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
