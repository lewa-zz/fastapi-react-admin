/** @file WIR 台账 API
 * 类型 · query key · queryOptions · mutation
 *
 * 接口前缀是 `/api/v1/sys/wir`（插件 `extend = "admin"` 多一层 `/sys`，
 * 见 `apps/api/backend/plugin/wir/AGENTS.md`），不是 `/api/v1/wir`。
 */
import {
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"

import { api, uploadFile, type PageData } from "../../api-client/client"

/** 雪花 ID 一律字符串，不要 `Number()`（硬纪律 6） */
export type WirType = {
  id: string
  type_cn: string
  type_en: string
}

/** 批复状态（后端 `wir_record.doc_status`，非空、默认 Pending Review；Running 是流转中态） */
export const DOC_STATUS = {
  pending: "Pending Review",
  approved: "approved",
  approvedAsNoted: "approved as noted",
  running: "Running",
} as const

/**
 * 审批实例状态（后端的 `wf_instance.status`，只读透传）。
 *
 * 后端 `GetWirRecordDetail` 的 `flow_*` 一组字段：**有流程的行才有值**，没有流程的五字段全 null。
 * 取的是**最新一轮**（`seq` 最大的那条实例）—— 驳回重提之后 `flow_seq` 是 2、状态看第 2 轮。
 */
export type WirFlowStatus =
  | "running"
  | "approved"
  | "rejected"
  | "withdrawn"
  | "terminated"

/**
 * 能不能发起流程 —— 行操作菜单和编辑抽屉的按钮共用这一条，两处规则不许漂。
 *
 * 只有「未提交」的台账才发得起来；**已经在跑的不能再发**：`wf_instance` 上有
 * `uk_wf_instance_active_key`（同业务对象只能有一个在途实例），再发一次后端直接报唯一约束。
 * 在途期间 `doc_status` 仍然是 `Pending Review`，所以光看 `doc_status` 挡不住这件事。
 */
export function canStartFlow(record: {
  doc_status: string | null
  flow_status: string | null
}): boolean {
  return (
    record.doc_status === DOC_STATUS.pending && record.flow_status !== "running"
  )
}

export type WirRecord = {
  id: string
  from_party: string | null
  tml_no: string | null
  pmweb_no: string | null
  doc_type: string | null
  discipline: string | null
  description: string | null
  drt_submitted: string | null
  pmx_submitted: string | null
  cb_inspection: string | null
  doc_status: string
  comment: string | null
  another_desc: string | null
  dc: string | null
  filepath: string | null
  /** 雪花 ID，字符串 */
  type_id: string | null
  type_cn: string | null
  type_en: string | null
  /** 审批实例（雪花 ID，字符串）；没有流程时为 null */
  flow_instance_id: string | null
  /** 最新一轮实例的状态；没有流程时为 null */
  flow_status: WirFlowStatus | null
  /** 第几轮（驳回重提会 +1）；没有流程时为 null */
  flow_seq: number | null
  /** 当前停在哪个节点 —— 只有 running 时有值，实例到终态后端会清空 */
  flow_current_node_id: string | null
  /** 流程结束时间（ISO 带偏移）；没有流程或还在跑时为 null */
  flow_finished_time: string | null
  created_time: string
  updated_time: string | null
}

export type WirStats = {
  total: number
  approved: number
  in_flow: number
}

/** 日期只到天，但接口字段是 datetime —— 统一发当天 00:00（按显示时区，见 `wall-time.ts`） */
export type WirRecordBody = {
  from_party: string | null
  tml_no: string | null
  pmweb_no: string | null
  doc_type: string | null
  discipline: string | null
  description: string | null
  drt_submitted: string | null
  pmx_submitted: string | null
  cb_inspection: string | null
  doc_status: string
  comment: string | null
  another_desc: string | null
  dc: string | null
  filepath: string | null
  /** 提交的是字符串，后端 pydantic 按 int 收（照样不能 `Number()`） */
  type_id: string | null
}

export type WirTypeBody = {
  type_cn: string
  type_en: string
}

export type WirRecordListParams = {
  page: number
  size: number
  dc?: string
  discipline?: string
  doc_status?: string
  type_id?: string
  search?: string
  /** 排序字段（后端白名单校验）；不传按默认 id desc */
  order_by?: string
  /** asc / desc */
  order?: "asc" | "desc"
}

const BASE = "/api/v1/sys/wir"

export const wirKeys = {
  all: ["wir"] as const,
  records: ["wir", "records"] as const,
  list: (p: WirRecordListParams) => [...wirKeys.records, "list", p] as const,
  stats: ["wir", "stats"] as const,
  types: ["wir", "types"] as const,
}

function qs(p: WirRecordListParams): string {
  const s = new URLSearchParams()
  s.set("page", String(p.page))
  s.set("size", String(p.size))
  if (p.dc) s.set("dc", p.dc)
  if (p.discipline) s.set("discipline", p.discipline)
  if (p.doc_status) s.set("doc_status", p.doc_status)
  if (p.type_id) s.set("type_id", p.type_id)
  if (p.search) s.set("search", p.search)
  if (p.order_by) s.set("order_by", p.order_by)
  if (p.order) s.set("order", p.order)
  return s.toString()
}

export const wirRecordsQuery = (p: WirRecordListParams) =>
  queryOptions({
    queryKey: wirKeys.list(p),
    queryFn: () => api.GET<PageData<WirRecord>>(`${BASE}?${qs(p)}`),
    // 翻页时保留上一页，避免表格闪空
    placeholderData: (prev) => prev,
  })

export const wirTypesQuery = queryOptions({
  queryKey: wirKeys.types,
  queryFn: () => api.GET<WirType[]>(`${BASE}/types`),
  // 类型是下拉参考数据，改一次之后所有页面共用同一份
  staleTime: 60_000,
})

/** 台账统计（总数 / 已批复 / 审批中）——列表的筛选不影响它 */
export const wirStatsQuery = queryOptions({
  queryKey: wirKeys.stats,
  queryFn: () => api.GET<WirStats>(`${BASE}/stats`),
})

function useInvalidateRecords() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: wirKeys.records })
}

function useInvalidateTypes() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: wirKeys.types })
}

export function useCreateWirRecord() {
  const invalidate = useInvalidateRecords()
  return useMutation({
    mutationFn: (body: WirRecordBody) => api.POST(BASE, { body }),
    onSuccess: invalidate,
    // 表单里内联显示后端的报错，全局 toast 再弹一遍只是噪音
    meta: { suppressErrorToast: true },
  })
}

export function useUpdateWirRecord() {
  const invalidate = useInvalidateRecords()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: WirRecordBody }) =>
      api.PUT(`${BASE}/${id}`, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useDeleteWirRecords() {
  const invalidate = useInvalidateRecords()
  return useMutation({
    mutationFn: (pks: string[]) => api.DELETE(BASE, { body: { pks } }),
    onSuccess: invalidate,
  })
}

/** 发起业务流程：上传待审核 PDF（multipart），后端建实例 + 记 DRT 提交日期 */
export function useStartWirFlow() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, file }: { id: string; file: File }) =>
      uploadFile<{ instance_id: string }>(`${BASE}/${id}/start-flow`, file, "file"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: wirKeys.records })
      void qc.invalidateQueries({ queryKey: wirKeys.stats })
    },
    meta: { suppressErrorToast: true },
  })
}

export function useCreateWirType() {
  const invalidate = useInvalidateTypes()
  return useMutation({
    mutationFn: (body: WirTypeBody) => api.POST(`${BASE}/types`, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useUpdateWirType() {
  const invalidate = useInvalidateTypes()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: WirTypeBody }) =>
      api.PUT(`${BASE}/types/${id}`, { body }),
    onSuccess: invalidate,
    meta: { suppressErrorToast: true },
  })
}

export function useDeleteWirType() {
  const invalidate = useInvalidateTypes()
  return useMutation({
    mutationFn: (id: string) => api.DELETE(`${BASE}/types/${id}`),
    onSuccess: invalidate,
  })
}