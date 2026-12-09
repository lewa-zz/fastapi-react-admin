/** @file 工作量主数据 API
 * 类型 · query key · queryOptions · mutation
 *
 * 接口前缀是 `/api/v1/sys/pm/work-items`（插件 `extend = "admin"` 多一层 `/sys`）。
 *
 * ⚠️ 编号（`code`，WK-001）唯一、创建后**不可改** —— 更新请求体里没有它。
 */
import {
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"

import { api, type PageData } from "../../api-client/client"

/** 数量 / 金额的出网形态（同材料页的 `Decimalish` 口径） */
export type Decimalish = number | string | null

/** 雪花 ID 一律字符串，不要 `Number()`（硬纪律 6） */
export type WorkItem = {
  id: string
  dc: string
  discipline: string
  name_cn: string
  code: string | null
  name_en: string | null
  unit: string | null
  qty: Decimalish
  in_price: Decimalish
  out_price: Decimalish
  remark: string | null
  active: boolean
  created_time: string
  updated_time: string | null
}

/** 创建 / 更新的请求体（没有 code —— 编号创建后不可改） */
export type WorkItemBody = {
  dc: string
  discipline: string
  name_cn: string
  code?: string | null
  name_en: string | null
  unit: string | null
  qty: string | null
  in_price: string | null
  out_price: string | null
  remark: string | null
  active: boolean
}

export type WorkItemListParams = {
  page: number
  size: number
  dc?: string
  discipline?: string
  active?: boolean
  search?: string
  order_by?: string
  order?: "asc" | "desc"
}

const BASE = "/api/v1/sys/pm/work-items"

/** `12.5000` / `12.5` / `null` → `12.5` / `12.5` / `null`；不是数字就当没有 */
export function toNumber(value: Decimalish): number | null {
  if (value === null || value === "") return null
  const n = typeof value === "number" ? value : Number(value)
  return Number.isFinite(n) ? n : null
}

export const workItemKeys = {
  all: ["pm-work-items"] as const,
  list: (p: WorkItemListParams) => [...workItemKeys.all, p] as const,
  detail: (id: string) => [...workItemKeys.all, "detail", id] as const,
}

function qs(p: WorkItemListParams): string {
  const s = new URLSearchParams()
  s.set("page", String(p.page))
  s.set("size", String(p.size))
  if (p.dc) s.set("dc", p.dc)
  if (p.discipline) s.set("discipline", p.discipline)
  if (p.active !== undefined) s.set("active", String(p.active))
  if (p.search) s.set("search", p.search)
  if (p.order_by) s.set("order_by", p.order_by)
  if (p.order) s.set("order", p.order)
  return s.toString()
}

export const workItemsQuery = (p: WorkItemListParams) =>
  queryOptions({
    queryKey: workItemKeys.list(p),
    queryFn: () => api.GET<PageData<WorkItem>>(`${BASE}?${qs(p)}`),
    placeholderData: (prev) => prev,
  })

function useInvalidate() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: workItemKeys.all })
}

export function useCreateWorkItem() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: WorkItemBody) => api.POST<WorkItem>(BASE, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useUpdateWorkItem() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Partial<WorkItemBody> }) =>
      api.PUT(BASE + `/${id}`, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useDeleteWorkItems() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (pks: string[]) => api.DELETE(BASE, { body: { pks } }),
    onSuccess: invalidate,
  })
}
