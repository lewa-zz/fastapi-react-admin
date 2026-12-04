/** @file 工单任务 API
 * 类型 · query key · queryOptions · mutation
 *
 * 接口前缀是 `/api/v1/sys/work-orders`（插件 `extend = "admin"` 多一层 `/sys`）。
 * 「新建工单」= POST，后端同时发起审批流（业务审批，见 `example_workorder` 插件）。
 */
import {
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"

import { api, type PageData } from "../../api-client/client"

/** 雪花 ID 一律字符串，不要 `Number()`（硬纪律 6） */
export type WorkOrder = {
  id: string
  title: string
  description: string | null
  /** high / medium / low */
  priority: string
  /** pending / approved / rejected —— 由审批流结束回调写回 */
  status: string
  /** 审批实例 ID，反查审批进度用 */
  instance_id: string | null
  created_time: string
  updated_time: string | null
}

export type WorkOrderBody = {
  title: string
  description: string | null
  priority: string
}

export type WorkOrderListParams = {
  page: number
  size: number
  /** 排序字段（后端白名单校验）；不传按默认 id desc */
  order_by?: string
  /** asc / desc */
  order?: "asc" | "desc"
}

const BASE = "/api/v1/sys/work-orders"

export const workOrderKeys = {
  all: ["work-order"] as const,
  list: (p: WorkOrderListParams) => [...workOrderKeys.all, "list", p] as const,
}

function qs(p: WorkOrderListParams): string {
  const s = new URLSearchParams()
  s.set("page", String(p.page))
  s.set("size", String(p.size))
  if (p.order_by) s.set("order_by", p.order_by)
  if (p.order) s.set("order", p.order)
  return s.toString()
}

export const workOrdersQuery = (p: WorkOrderListParams) =>
  queryOptions({
    queryKey: workOrderKeys.list(p),
    queryFn: () => api.GET<PageData<WorkOrder>>(`${BASE}?${qs(p)}`),
    // 翻页时保留上一页，避免表格闪空
    placeholderData: (prev) => prev,
  })

export function useCreateWorkOrder() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: WorkOrderBody) => api.POST(BASE, { body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: workOrderKeys.all }),
    // 表单里内联显示后端的报错，全局 toast 再弹一遍只是噪音
    meta: { suppressErrorToast: true },
  })
}
