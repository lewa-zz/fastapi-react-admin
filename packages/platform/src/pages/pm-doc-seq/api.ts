/** @file 单据编号序列 API（M1 只读）
 * 类型 · query key · queryOptions
 *
 * 接口前缀是 `/api/v1/sys/pm/*`（插件 `extend = "admin"` 多一层 `/sys`，同 materials）。
 *
 * ⚠️ 这里**只有读**：真正的取号（`next_number`）发生在 M3/M5 建单据的**事务里**，
 * 由后端 service 调用。HTTP 单独取号会在「号发出去了、单据没建成」时留下空号。
 * 所以前端拿到的 `number` 永远只是**预览**，不构成承诺。
 */
import { queryOptions } from "@tanstack/react-query"

import { api, type PageData } from "../../api-client/client"

/**
 * 序列行。⚠️ 后端**刻意不返回 `id`**（雪花 ID 过 JSON 会掉精度，硬纪律 6），
 * 一行的唯一性由 `(project, dc, pack, doc_type)` 四列表达 —— 列表拿它当 key。
 */
export type DocSeq = {
  project: string
  /** DC1–DC5 */
  dc: string
  /** MAIN 主楼 / FITOUT */
  pack: string
  /** AUT 授权 / QIN 询价 / QTN 报价 */
  doc_type: string
  /** 编号前缀，不含序号 */
  prefix: string
  /** 下一个要发出的序号（`next_val` 是「下一个」，不是「已发条数」） */
  next_val: number
  created_time: string
  updated_time: string | null
}

const BASE = "/api/v1/sys/pm"

export type DocSeqFilter = {
  dc?: string
  pack?: string
  doc_type?: string
}

export const docSeqKeys = {
  all: ["pm-doc-seq"] as const,
  list: (p: DocSeqFilter) => [...docSeqKeys.all, "list", p] as const,
  next: (p: Required<DocSeqFilter>) => [...docSeqKeys.all, "next", p] as const,
}

function qs(params: Record<string, string | number | undefined>): string {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") s.set(k, String(v))
  }
  return s.toString()
}

export const docSeqListQuery = (p: DocSeqFilter = {}) =>
  queryOptions({
    queryKey: docSeqKeys.list(p),
    // 30 行封顶（5 DC × 2 标段 × 3 单据），不分页
    queryFn: () => api.GET<PageData<DocSeq>>(`${BASE}/doc-seqs?${qs({ ...p, page: 1, size: 50 })}`),
  })

export const docSeqNextQuery = (p: Required<DocSeqFilter>) =>
  queryOptions({
    queryKey: docSeqKeys.next(p),
    queryFn: () => api.GET<{ number: string }>(`${BASE}/doc-seq/next?${qs(p)}`),
    // 预览随时可能被别人推进，别吃缓存
    staleTime: 0,
  })
