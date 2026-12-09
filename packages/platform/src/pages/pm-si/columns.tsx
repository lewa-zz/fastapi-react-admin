/* 列定义 + 行操作（按钮用 <Can> 包住）*/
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
import type { Si } from "./api"
import type { features } from "./table-features"

const col = createColumnHelper<typeof features, Si>()

type T = (k: string, vars?: Record<string, unknown>) => string

/** 状态 → 色（DRAFT 草稿 / ISSUED 已发出 / CLOSED 已归档） */
const STATUS_TONE: Record<string, Tone> = {
  DRAFT: "muted",
  ISSUED: "info",
  CLOSED: "success",
}

const STATUS_LABEL: Record<string, string> = {
  DRAFT: "草稿",
  ISSUED: "已发出",
  CLOSED: "已归档",
}

const TRUNCATE_CELL = "block max-w-[16rem] truncate"

export function buildColumns(
  onView: (r: Si) => void,
  onEdit: (r: Si) => void,
  onDelete: (r: Si) => void,
  t: T,
) {
  return [
    buildSelectColumn(col, {}, t),
    col.accessor("si_no", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("编号")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className="font-mono text-xs">{getValue()}</span>
      ),
    }),
    col.accessor("dc", {
      header: t("楼栋"),
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap">{getValue()}</span>
      ),
    }),
    col.accessor("pack", {
      header: t("标段"),
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap">
          {getValue() === "FITOUT" ? "FITOUT" : "主楼"}
        </span>
      ),
    }),
    col.accessor("title", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("标题")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className="font-medium">{getValue() || "—"}</span>
      ),
    }),
    col.accessor("status", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("状态")}</SortableHeader>,
      cell: ({ getValue }) => {
        const value = getValue()
        return (
          <StatusPill tone={STATUS_TONE[value] ?? "muted"}>
            {STATUS_LABEL[value] ?? value}
          </StatusPill>
        )
      },
    }),
    col.accessor("issued_by", {
      header: t("发出方"),
      cell: ({ getValue }) => (
        <span className={TRUNCATE_CELL} title={getValue() ?? undefined}>
          {getValue() ?? "—"}
        </span>
      ),
    }),
    col.accessor("reply_due", {
      header: t("要求完成时间"),
      cell: ({ getValue }) => {
        const value = getValue()
        if (!value) return <EmptyCell />
        return (
          <span className="whitespace-nowrap text-muted-foreground">
            {formatDateTime(value)}
          </span>
        )
      },
    }),
    col.accessor("confirmed_by", {
      header: t("确认人"),
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap">{getValue() ?? "—"}</span>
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
                aria-label={t("操作 {{name}}", {
                  name: row.original.title || row.original.si_no,
                })}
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
            <Can perm="pm:si:edit" fallback={null}>
              <DropdownMenuItem onClick={() => onEdit(row.original)}>
                <IconPencil className="size-4" />
                {t("编辑")}
              </DropdownMenuItem>
            </Can>
            <Can perm="pm:si:del">
              <DropdownMenuItem
                variant="destructive"
                onClick={() => onDelete(row.original)}
              >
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
  si_no: "编号",
  dc: "楼栋",
  pack: "标段",
  title: "标题",
  status: "状态",
  issued_by: "发出方",
  reply_due: "要求完成时间",
  confirmed_by: "确认人",
  created_time: "创建时间",
}
