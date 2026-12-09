/* 列定义 + 行操作（按钮用 <Can> 包住） */
import { createColumnHelper } from "@tanstack/react-table"
import { IconDotsVertical, IconPencil, IconTrash } from "@tabler/icons-react"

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
import { StatusPill } from "../_shared/status"
import { SortableHeader } from "../_shared/sortable-header"
import { toNumber, type WorkItem } from "./api"
import type { features } from "./table-features"

const col = createColumnHelper<typeof features, WorkItem>()

type T = (k: string, vars?: Record<string, unknown>) => string

export function buildColumns(
  onEdit: (r: WorkItem) => void,
  onDelete: (r: WorkItem) => void,
  t: T,
) {
  return [
    buildSelectColumn(col, {}, t),
    col.accessor("code", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("编号")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className="font-mono text-xs">{getValue() ?? "—"}</span>
      ),
    }),
    col.accessor("name_cn", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("中文名")}</SortableHeader>,
      cell: ({ getValue }) => <span className="font-medium">{getValue()}</span>,
    }),
    col.accessor("dc", {
      header: t("楼栋"),
      cell: ({ getValue }) => <span className="whitespace-nowrap">{getValue()}</span>,
    }),
    col.accessor("discipline", {
      header: t("专业"),
      cell: ({ getValue }) => <span className="whitespace-nowrap">{getValue()}</span>,
    }),
    col.accessor("unit", {
      header: t("单位"),
      cell: ({ getValue }) => <span className="whitespace-nowrap">{getValue() ?? "—"}</span>,
    }),
    col.accessor("qty", {
      header: t("数量"),
      cell: ({ getValue }) => {
        const n = toNumber(getValue())
        return n === null ? <EmptyCell /> : <span className="tabular-nums">{n.toFixed(4)}</span>
      },
    }),
    col.accessor("in_price", {
      header: t("报入价"),
      cell: ({ getValue }) => {
        const n = toNumber(getValue())
        return n === null ? <EmptyCell /> : <span className="tabular-nums">{n.toFixed(4)}</span>
      },
    }),
    col.accessor("out_price", {
      header: t("报出价"),
      cell: ({ getValue }) => {
        const n = toNumber(getValue())
        return n === null ? <EmptyCell /> : <span className="tabular-nums">{n.toFixed(4)}</span>
      },
    }),
    col.accessor("active", {
      header: t("状态"),
      cell: ({ getValue }) => (
        <StatusPill tone={getValue() ? "success" : "muted"}>{getValue() ? t("启用") : t("停用")}</StatusPill>
      ),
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
                aria-label={t("操作 {{name}}", { name: row.original.name_cn })}
              />
            }
          >
            <IconDotsVertical className="size-4" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-32">
            <Can perm="pm:work:edit" fallback={null}>
              <DropdownMenuItem onClick={() => onEdit(row.original)}>
                <IconPencil className="size-4" />
                {t("编辑")}
              </DropdownMenuItem>
            </Can>
            <Can perm="pm:work:del">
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
  code: "编号",
  name_cn: "中文名",
  dc: "楼栋",
  discipline: "专业",
  unit: "单位",
  qty: "数量",
  in_price: "报入价",
  out_price: "报出价",
  active: "状态",
  created_time: "创建时间",
}
