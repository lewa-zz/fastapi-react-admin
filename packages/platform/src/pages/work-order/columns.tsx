/* 列定义 */
import { createColumnHelper } from "@tanstack/react-table"

import { formatDateTime } from "@admin/i18n"

import { StatusPill, type Tone } from "../_shared/status"
import type { WorkOrder } from "./api"
import type { features } from "./table-features"

const col = createColumnHelper<typeof features, WorkOrder>()

type T = (k: string, vars?: Record<string, unknown>) => string

const PRIORITY_TONE: Record<string, Tone> = {
  high: "danger",
  medium: "warning",
  low: "muted",
}

const STATUS_TONE: Record<string, Tone> = {
  pending: "info",
  approved: "success",
  rejected: "danger",
}

export function buildColumns(t: T) {
  return [
    col.accessor("title", {
      header: t("标题"),
      cell: ({ getValue }) => (
        <span className="block max-w-[24rem] min-w-[10rem] whitespace-normal break-words">
          {getValue()}
        </span>
      ),
    }),
    col.accessor("priority", {
      header: t("优先级"),
      cell: ({ getValue }) => {
        const value = getValue()
        return (
          <StatusPill tone={PRIORITY_TONE[value] ?? "muted"}>
            {value === "high" ? t("高") : value === "medium" ? t("中") : value === "low" ? t("低") : value}
          </StatusPill>
        )
      },
    }),
    col.accessor("status", {
      header: t("审批状态"),
      cell: ({ getValue }) => {
        const value = getValue()
        const label =
          value === "pending"
            ? t("待审批")
            : value === "approved"
              ? t("已通过")
              : value === "rejected"
                ? t("已驳回")
                : value
        return <StatusPill tone={STATUS_TONE[value] ?? "muted"}>{label}</StatusPill>
      },
    }),
    col.accessor("created_time", {
      header: t("创建时间"),
      cell: ({ getValue }) => (
        <span className="text-sm text-muted-foreground tabular-nums whitespace-nowrap">
          {formatDateTime(getValue())}
        </span>
      ),
    }),
  ]
}

export const COLUMN_LABELS: Record<string, string> = {
  title: "标题",
  priority: "优先级",
  status: "审批状态",
  created_time: "创建时间",
}
