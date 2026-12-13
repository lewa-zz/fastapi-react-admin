/* 列定义 + 行操作（按钮用 <Can> 包住） */
import { createColumnHelper } from "@tanstack/react-table"
import { IconDotsVertical, IconEye, IconPencil, IconTrash } from "@tabler/icons-react"

import { formatDateTime } from "@admin/i18n"
import { Button } from "@admin/ui/components/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@admin/ui/components/dropdown-menu"

import { Can } from "../../auth/can"
import { EmptyCell } from "../_shared/cells"
import { buildSelectColumn } from "../_shared/select-column"
import { StatusPill, type Tone } from "../_shared/status"
import { SortableHeader } from "../_shared/sortable-header"
import { toNumber, type Quote } from "./api"
import type { features } from "./table-features"

const col = createColumnHelper<typeof features, Quote>()

type T = (k: string, vars?: Record<string, unknown>) => string

/** 状态 → 色（DRAFT 草稿 / CONFIRMED 已确认 / SENT 已发送 / CLOSED 已归档） */
const STATUS_TONE: Record<string, Tone> = {
  DRAFT: "muted",
  CONFIRMED: "success",
  SENT: "info",
  CLOSED: "muted",
}

const STATUS_LABEL: Record<string, string> = {
  DRAFT: "草稿",
  CONFIRMED: "已确认",
  SENT: "已发送",
  CLOSED: "已归档",
}

export function buildColumns(
  onView: (r: Quote) => void,
  onEdit: (r: Quote) => void,
  onDelete: (r: Quote) => void,
  t: T,
) {
  return [
    buildSelectColumn(col, {}, t),
    col.accessor("quote_no", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("编号")}</SortableHeader>,
      cell: ({ getValue }) => <span className="font-mono text-xs">{getValue()}</span>,
    }),
    col.accessor("dc", {
      header: t("楼栋"),
      cell: ({ getValue }) => <span className="whitespace-nowrap">{getValue()}</span>,
    }),
    col.accessor("pack", {
      header: t("标段"),
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap">{getValue() === "FITOUT" ? "FITOUT" : t("主楼")}</span>
      ),
    }),
    col.accessor("status", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("状态")}</SortableHeader>,
      cell: ({ getValue }) => {
        const value = getValue()
        return <StatusPill tone={STATUS_TONE[value] ?? "muted"}>{t(STATUS_LABEL[value] ?? value)}</StatusPill>
      },
    }),
    col.accessor("currency", {
      header: t("币种"),
      cell: ({ getValue }) => <span className="whitespace-nowrap">{getValue()}</span>,
    }),
    col.accessor("total_amount", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("金额")}</SortableHeader>,
      cell: ({ getValue }) => {
        const n = toNumber(getValue())
        if (n === null) return <EmptyCell />
        return <span className="tabular-nums">{n.toFixed(2)}</span>
      },
    }),
    col.accessor("si_no", {
      header: t("指令单编号"),
      cell: ({ getValue }) => {
        const value = getValue()
        if (!value) return <EmptyCell />
        return (
          <span className="whitespace-nowrap font-mono text-xs" title={value}>
            {value}
          </span>
        )
      },
    }),
    col.accessor("si_title", {
      header: t("指令单标题"),
      cell: ({ getValue }) => {
        const value = getValue()
        if (!value) return <EmptyCell />
        return (
          <span className="block max-w-56 truncate" title={value}>
            {value}
          </span>
        )
      },
    }),
    col.accessor("created_time", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("创建时间")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className="text-sm text-muted-foreground tabular-nums whitespace-nowrap">
          {formatDateTime(getValue())}
        </span>
      ),
    }),
    col.display({
      id: "actions",
      header: () => <span className="sr-only">{t("操作")}</span>,
      cell: ({ row }) => (
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button
                variant="ghost"
                size="icon"
                className="size-7"
                aria-label={t("操作 {{name}}", { name: row.original.quote_no })}
              />
            }
          >
            <IconDotsVertical className="size-4" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-32">
            <DropdownMenuItem onClick={() => onView(row.original)}>
              <IconEye className="size-4" />
              {t("查看")}
            </DropdownMenuItem>
            <Can perm="pm:quote:edit" fallback={null}>
              <DropdownMenuItem onClick={() => onEdit(row.original)}>
                <IconPencil className="size-4" />
                {t("编辑")}
              </DropdownMenuItem>
            </Can>
            <Can perm="pm:quote:del">
              <DropdownMenuItem variant="destructive" onClick={() => onDelete(row.original)}>
                <IconTrash className="size-4" />
                {t("删除")}
              </DropdownMenuItem>
            </Can>
          </DropdownMenuContent>
        </DropdownMenu>
      ),
    }),
  ]
}

/** 「列」下拉里显示的中文名 */
export const COLUMN_LABELS: Record<string, string> = {
  quote_no: "编号",
  dc: "楼栋",
  pack: "标段",
  status: "状态",
  currency: "币种",
  total_amount: "金额",
  si_no: "指令单编号",
  si_title: "指令单标题",
  created_time: "创建时间",
}

/**
 * 抽取锚点 —— **永不调用**，只为让抽取器看见字面量。
 *
 * 本文件的这些标签表 —— `STATUS_LABEL` 与标段那一格 —— 值都是中文原文，
 * 渲染处用 `t(常量[x])` 翻（同 `_shared/status.tsx` 的 `STATUS_META`）。
 * 但抽取器与 `i18n:check` 只认**字符串字面量**，静态分析看不进 `t(变量)`，
 * 所以在这里再列一遍。加新文案时记得同步，否则 `pnpm i18n:check` 不会提醒漏翻。
 */
export function _i18nExtractionAnchors(t: (k: string) => string) {
  return [t("草稿"), t("已确认"), t("已发送"), t("已归档"), t("主楼")]
}
