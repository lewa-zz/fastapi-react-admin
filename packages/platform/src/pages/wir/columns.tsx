/* 列定义 + 行操作（行操作走 `_shared/cells.tsx` 的 RowActions）*/
import { Link } from "@tanstack/react-router"
import { createColumnHelper } from "@tanstack/react-table"
import {
  IconGitBranch,
  IconPencil,
  IconPlayerPlay,
  IconTrash,
} from "@tabler/icons-react"

import { formatDateTime } from "@admin/i18n"
import { ACTIONS_COLUMN_ID } from "@admin/ui/components/data-table"

import { buildSelectColumn } from "../_shared/select-column"
import { RowActions } from "../_shared/cells"
import { StatusPill, type Tone } from "../_shared/status"
import { DOC_STATUS, canStartFlow, type WirFlowStatus, type WirRecord } from "./api"
import type { features } from "./table-features"

import { SortableHeader } from "../_shared/sortable-header"
const col = createColumnHelper<typeof features, WirRecord>()

type T = (k: string, vars?: Record<string, unknown>) => string

/** 批复状态的色：已批复绿、带意见黄、未提交 / 审批中蓝 */
const STATUS_TONE: Record<string, Tone> = {
  [DOC_STATUS.approved]: "success",
  [DOC_STATUS.approvedAsNoted]: "warning",
  [DOC_STATUS.pending]: "info",
  [DOC_STATUS.running]: "info",
}

/** 批复状态的显示文案（键是后端存的英文值） */
export const DOC_STATUS_LABEL: Record<string, string> = {
  [DOC_STATUS.approved]: "已批复",
  [DOC_STATUS.approvedAsNoted]: "批复（带意见）",
  [DOC_STATUS.pending]: "Pending Review",
  [DOC_STATUS.running]: "审批中",
}

/**
 * 审批实例状态的显示文案。键是后端 `wf_instance.status` 的原值。
 *
 * 值和 `DOC_STATUS_LABEL` 一样是「中文原文」—— 调用处要过一层 `t()` 才跟语言走
 * （模块级常量拿不到 hook，见 i18n 分册「模块级常量翻不了」）。
 */
export const FLOW_STATUS_LABEL: Record<WirFlowStatus, string> = {
  running: "审批中",
  approved: "已批复",
  rejected: "已驳回",
  withdrawn: "已撤回",
  terminated: "已终止",
}

/**
 * 审批实例状态的色：在途蓝 · 批复绿 · 驳回红 · 撤回灰 · 终止黄。
 *
 * 驳回和终止都「不正常结束」，但一个是审批人否了、一个是流程被停掉，
 * 文案不同、色也分开 —— 一列里两个红药丸会被读成同一件事。
 */
const FLOW_STATUS_TONE: Record<WirFlowStatus, Tone> = {
  running: "info",
  approved: "success",
  rejected: "danger",
  withdrawn: "muted",
  terminated: "warning",
}

/**
 * 🔴 「检查内容」放在**第一列**，而且不许截断。
 *
 * 实测这份台账里最长的一条 61 个字（`WIR Ledger_toDB.xlsx`），原来那格是
 * `line-clamp-2 max-w-72` —— 两行以后就没了，而这一列正是「这条记录到底在检查什么」，
 * 截掉之后整张表只剩编号，看不出内容。
 *
 * 单元格默认是 `whitespace-nowrap`（`table.tsx` 的 `TableCell`），所以这里必须
 * 显式 `whitespace-normal` + `break-words`：长编号（`PMWeb 编号` 最长 166 字符）
 * 里没有空格，光换行断不开。宽度用 `max-w-*` 给上限，让它在多行里铺开而不是
 * 把整张表撑出屏幕。
 */
const DESCRIPTION_CELL =
  "block max-w-[34rem] min-w-[14rem] text-sm whitespace-normal break-words"

/** 编号 / 类型这类长文本：可以换行，但别无限宽 —— 否则一行占掉半张表 */
const WRAP_CELL = "block max-w-[16rem] whitespace-normal break-words"

export function buildColumns(
  onEdit: (r: WirRecord) => void,
  onDelete: (r: WirRecord) => void,
  onStartFlow: (r: WirRecord) => void,
  t: T
) {
  return [
    buildSelectColumn(col, {}, t),
    col.accessor("description", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("检查内容")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className={DESCRIPTION_CELL}>{getValue() ?? "—"}</span>
      ),
    }),
    col.accessor("type_cn", {
      header: t("类型"),
      cell: ({ row }) => (
        <span className={WRAP_CELL}>
          {row.original.type_cn ?? row.original.type_en ?? "—"}
        </span>
      ),
    }),
    col.accessor("dc", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("所属 DC")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap">{getValue() ?? "—"}</span>
      ),
    }),
    col.accessor("discipline", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("专业")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap">{getValue() ?? "—"}</span>
      ),
    }),
    col.accessor("doc_status", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("批复状态")}</SortableHeader>,
      cell: ({ getValue }) => {
        const value = getValue()
        if (!value) return <span className="text-muted-foreground">—</span>
        return (
          <StatusPill tone={STATUS_TONE[value] ?? "muted"}>
            {DOC_STATUS_LABEL[value] ?? value}
          </StatusPill>
        )
      },
    }),
    col.accessor("flow_status", {
      /**
       * 不加 `SortableHeader`：后端排序白名单里没有 `flow_status`
       * （`wir_service.get_record_list` 只认台账自己的列，flow_* 是回连出来的）。
       * 挂一个点了不生效的表头比不能点更糟。
       */
      header: t("流程状态"),
      cell: ({ row }) => {
        const status = row.original.flow_status
        if (!status) return <span className="text-muted-foreground">—</span>
        const seq = row.original.flow_seq
        return (
          <div className="flex items-center gap-1.5 whitespace-nowrap">
            <StatusPill tone={FLOW_STATUS_TONE[status] ?? "muted"}>
              {t(FLOW_STATUS_LABEL[status] ?? status)}
            </StatusPill>
            {/* 第 2 轮之后才标出来：第 1 轮是默认情况，每行都写「第 1 轮」只是噪音 */}
            {seq !== null && seq > 1 && (
              <span className="text-xs text-muted-foreground tabular-nums">
                {t("第 {{n}} 轮", { n: seq })}
              </span>
            )}
          </div>
        )
      },
    }),
    col.accessor("tml_no", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("TML 编号")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className={`${WRAP_CELL} font-mono text-xs`}>
          {getValue() ?? "—"}
        </span>
      ),
    }),
    col.accessor("pmweb_no", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("PMWeb 编号")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className={`${WRAP_CELL} font-mono text-xs`}>
          {getValue() ?? "—"}
        </span>
      ),
    }),
    col.accessor("drt_submitted", {
      header: ({ column }: any) => <SortableHeader column={column}>{t("DRT 提交日期")}</SortableHeader>,
      cell: ({ getValue }) => (
        <span className="text-sm text-muted-foreground tabular-nums whitespace-nowrap">
          {formatDateTime(getValue())}
        </span>
      ),
    }),
    col.display({
      id: ACTIONS_COLUMN_ID,
      header: () => <span className="sr-only">{t("操作")}</span>,
      cell: ({ row }) => {
        const r = row.original
        return (
          <RowActions
            label={r.tml_no ?? r.pmweb_no ?? r.id}
            /*
             * 「查看流程」是 `render` 成 `<Link>` 的那一项 —— 🔴 菜单跳走时必须换 key 重挂，
             * 只关不卸的话它（portal 在 `<body>` 上）会跟着停在审批中心那一页上挡住操作区：
             * 导航和关闭落在同一次提交里，这个 tab 进了后台、Base UI 等不到退场动画（shell 分册）。
             * `_shared/cells.tsx` 的 RowActions 已经内置了这件事，所以这里不自己写菜单。
             */
            items={[
              {
                key: "flow",
                label: t("查看流程"),
                icon: IconGitBranch,
                hidden: !r.flow_instance_id,
                render: (
                  <Link
                    to="/workflow/inbox"
                    search={{ id: r.flow_instance_id ?? undefined }}
                  />
                ),
                testId: "wir-view-flow",
              },
              {
                key: "start",
                label: t("发起流程"),
                icon: IconPlayerPlay,
                perm: "wir:record:start",
                hidden: !canStartFlow(r),
                onClick: () => onStartFlow(r),
                testId: "wir-start-flow",
              },
              {
                key: "edit",
                label: t("编辑"),
                icon: IconPencil,
                perm: "wir:record:edit",
                onClick: () => onEdit(r),
              },
              {
                key: "del",
                label: t("删除"),
                icon: IconTrash,
                perm: "wir:record:del",
                danger: true,
                onClick: () => onDelete(r),
              },
            ]}
          />
        )
      },
    }),
  ]
}

export const COLUMN_LABELS: Record<string, string> = {
  description: "检查内容",
  type_cn: "类型",
  dc: "所属 DC",
  discipline: "专业",
  doc_status: "批复状态",
  flow_status: "流程状态",
  tml_no: "TML 编号",
  pmweb_no: "PMWeb 编号",
  drt_submitted: "DRT 提交日期",
}