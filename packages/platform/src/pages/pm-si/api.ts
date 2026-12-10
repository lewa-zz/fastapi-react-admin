/** @file SI 指令单 API
 * 类型 · query key · queryOptions · mutation
 *
 * 接口前缀是 `/api/v1/sys/pm/si*`（插件 `extend = "admin"` 多一层 `/sys`，同 doc-seq）。
 *
 * ⚠️ 编号（`si_no`）由后端在创建事务里生成，**不可改** —— 创建 / 更新的请求体里都没有它。
 */
import {
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"

import { api, uploadFile, type PageData } from "../../api-client/client"

/** 数量 / 金额的出网形态（同报价单页的 `Decimalish` 口径） */
export type Decimalish = number | string | null

/** 雪花 ID 一律字符串，不要 `Number()`（硬纪律 6） */
export type Si = {
  id: string
  si_no: string
  dc: string
  pack: string
  title: string
  content: string | null
  status: string
  issued_by: string | null
  /** 发出方编号（对方自己的编号，可空；与系统生成的 `si_no` 无关） */
  issued_no: string | null
  issued_date: string | null
  reply_due: string | null
  confirmed_by: string | null
  confirmed_at: string | null
  sent_at: string | null
  archived: boolean
  remark: string | null
  created_time: string
  updated_time: string | null
  /**
   * 聚合字段（后端 `get_si_detail` 现查关联的报入 / 报出单）——
   * 列表与详情都下发，没有关联单时是 `null`
   */
  in_quote_no: string | null
  out_quote_no: string | null
  in_total_amount: Decimalish
  out_total_amount: Decimalish
}

/** SI 附件行 */
export type SiFile = {
  id: string
  si_id: string
  file_id: string
  kind: string
  name: string
  created_time: string
}

/** 创建 / 更新的请求体（没有 si_no —— 编号后端生成、不可改） */
export type SiBody = {
  dc: string
  pack: string
  title: string
  content: string | null
  issued_by: string | null
  /** 发出方编号（可空） */
  issued_no: string | null
  issued_date: string | null
  reply_due: string | null
  remark: string | null
}

export type SiListParams = {
  page: number
  size: number
  dc?: string
  pack?: string
  status?: string
  search?: string
}

const BASE = "/api/v1/sys/pm/si"

export const siKeys = {
  all: ["pm-si"] as const,
  list: (p: SiListParams) => [...siKeys.all, p] as const,
  detail: (id: string) => [...siKeys.all, "detail", id] as const,
  files: (id: string) => [...siKeys.all, "files", id] as const,
}

function qs(p: SiListParams): string {
  const s = new URLSearchParams()
  s.set("page", String(p.page))
  s.set("size", String(p.size))
  if (p.dc) s.set("dc", p.dc)
  if (p.pack) s.set("pack", p.pack)
  if (p.status) s.set("status", p.status)
  if (p.search) s.set("search", p.search)
  return s.toString()
}

export const sisQuery = (p: SiListParams) =>
  queryOptions({
    queryKey: siKeys.list(p),
    queryFn: () => api.GET<PageData<Si>>(`${BASE}?${qs(p)}`),
    placeholderData: (prev) => prev,
  })

export const siQuery = (id: string) =>
  queryOptions({
    queryKey: siKeys.detail(id),
    queryFn: () => api.GET<Si>(`${BASE}/${id}`),
    enabled: Boolean(id),
  })

export const siFilesQuery = (id: string) =>
  queryOptions({
    queryKey: siKeys.files(id),
    queryFn: () => api.GET<SiFile[]>(`${BASE}/${id}/files`),
    enabled: Boolean(id),
  })

function useInvalidate() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: siKeys.all })
}

export function useCreateSi() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: SiBody) => api.POST<Si>(BASE, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useUpdateSi() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Partial<SiBody> }) =>
      api.PUT(BASE + `/${id}`, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useDeleteSis() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (pks: string[]) => api.DELETE(BASE, { body: { pks } }),
    onSuccess: invalidate,
  })
}

/** 确认（确认后发出并邮件通知）。收件人可空（不传则取往来单位默认收件人） */
export function useConfirmSi() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({
      id,
      toAddrs,
      ccAddrs,
    }: {
      id: string
      toAddrs?: string[]
      ccAddrs?: string[]
    }) =>
      api.POST<Si>(`${BASE}/${id}/confirm`, {
        body: { to_addrs: toAddrs, cc_addrs: ccAddrs },
      }),
    onSuccess: invalidate,
  })
}

/** 归档（关闭） */
export function useArchiveSi() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (id: string) => api.POST<Si>(`${BASE}/${id}/archive`),
    onSuccess: invalidate,
  })
}

/** 下发（重新发送邮件） */
export function useSendSi() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({
      id,
      toAddrs,
      ccAddrs,
    }: {
      id: string
      toAddrs?: string[]
      ccAddrs?: string[]
    }) =>
      api.POST<Si>(`${BASE}/${id}/send`, {
        body: { to_addrs: toAddrs, cc_addrs: ccAddrs },
      }),
    onSuccess: invalidate,
  })
}

/** 上传附件（multipart，走 rustfs） */
export function useUploadSiFile() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, file, kind }: { id: string; file: File; kind: string }) =>
      uploadFile<SiFile>(`${BASE}/${id}/files?kind=${encodeURIComponent(kind)}`, file),
    onSuccess: invalidate,
  })
}
