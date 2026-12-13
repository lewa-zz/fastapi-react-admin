/*页面本体：QueryBar + DataTable（邮件日志，只读）+ 测试发信抽屉*/
import * as React from "react"
import { useTranslation } from "react-i18next"
import {
  columnVisibilityFeature,
  createColumnHelper,
  rowPaginationFeature,
  tableFeatures,
  useTable,
  type ColumnVisibilityState,
} from "@tanstack/react-table"
import { useQuery } from "@tanstack/react-query"
import { IconSend } from "@tabler/icons-react"

import { formatDateTime } from "@admin/i18n"
import { Button } from "@admin/ui/components/button"
import {
  DataTable,
  DataTableColumnVisibility,
} from "@admin/ui/components/data-table"
import {
  QueryBar,
  countActive,
  type FilterField,
} from "@admin/ui/components/query-bar"

import { Can } from "../../auth/can"
import { PageHeader } from "../../shell/page-header"
import { ListBody, PageShell } from "../_shared/page-shell"
import { RefreshButton, ResetButton } from "../_shared/filters"
import { listState } from "../_shared/list-query"
import { DEFAULT_PAGE_SIZE } from "../_shared/pagination"
import { StatusPill, type Tone } from "../_shared/status"
import { useQuerySearch } from "../_shared/use-query-search"
import {
  mailLogKeys,
  mailLogsQuery,
  type MailLog,
  type MailLogListParams,
} from "./api"
import { TestMailSheet } from "./test-sheet"

/** 只读日志：列显隐 + 分页，不要行选中/排序（后端没有 sort 入参，同 sms-log） */
const features = tableFeatures({
  columnVisibilityFeature,
  rowPaginationFeature,
})

/** 业务类型 → 中文名（SI 指令单 / QUOTE 报价） */
const BIZ_TYPE_LABEL: Record<string, string> = {
  SI: "指令单",
  QUOTE: "报价单",
}

/** 结果 → 色（OK 成功 / FAIL 失败） */
const RESULT_TONE: Record<string, Tone> = {
  OK: "success",
  FAIL: "danger",
}

const RESULT_LABEL: Record<string, string> = {
  OK: "成功",
  FAIL: "失败",
}

const BIZ_TYPE_OPTIONS = [
  { value: "SI", label: "指令单" },
  { value: "QUOTE", label: "报价单" },
]

const FIELDS: FilterField[] = [
  {
    key: "biz_type",
    label: "业务类型",
    type: "select",
    group: "基本信息",
    defaultVisible: true,
    options: BIZ_TYPE_OPTIONS,
  },
]

const col = createColumnHelper<typeof features, MailLog>()

const TRUNCATE_CELL = "block max-w-[16rem] truncate"

export type MailLogPageSearch = {
  page?: number
  size?: number
  f?: string
  biz_type?: string
}

export function PmMailLogPage({
  search = {},
  onSearchChange,
}: {
  search?: MailLogPageSearch
  onSearchChange?: (next: MailLogPageSearch) => void
}) {
  const { t } = useTranslation()
  const page = search.page ?? 1
  const size = search.size ?? DEFAULT_PAGE_SIZE

  const [columnVisibility, setColumnVisibility] =
    React.useState<ColumnVisibilityState>({})
  const [sheetOpen, setSheetOpen] = React.useState(false)

  const patch = React.useCallback(
    (next: Partial<MailLogPageSearch>) => onSearchChange?.({ ...search, ...next }),
    [onSearchChange, search],
  )

  const q = useQuerySearch({
    fields: FIELDS,
    search,
    onSearchChange,
    refreshKey: mailLogKeys.all,
  })

  const listQuery = useQuery(
    mailLogsQuery({ page, size, ...q.params } as MailLogListParams),
  )
  const { data, isFetching } = listQuery
  const list = listState(listQuery)
  const rows = data?.items ?? []
  const total = data?.total ?? 0

  const columns = React.useMemo(
    () => [
      col.accessor("biz_type", {
        header: t("业务类型"),
        cell: ({ getValue }) => {
          const value = getValue()
          return <span className="whitespace-nowrap">{t(BIZ_TYPE_LABEL[value] ?? value)}</span>
        },
      }),
      col.accessor("biz_no", {
        header: t("业务单号"),
        cell: ({ getValue }) => {
          const value = getValue()
          return value ? (
            <span className="font-mono text-xs">{value}</span>
          ) : (
            <span className="text-muted-foreground">—</span>
          )
        },
      }),
      col.accessor("to_addrs", {
        header: t("收件人"),
        cell: ({ getValue }) => (
          <span className={TRUNCATE_CELL} title={getValue() ?? undefined}>
            {getValue() ?? "—"}
          </span>
        ),
      }),
      col.accessor("subject", {
        header: t("主题"),
        cell: ({ getValue }) => (
          <span className={TRUNCATE_CELL} title={getValue() ?? undefined}>
            {getValue() ?? "—"}
          </span>
        ),
      }),
      col.accessor("result", {
        header: t("结果"),
        cell: ({ getValue }) => {
          const value = getValue()
          return (
            <StatusPill tone={RESULT_TONE[value] ?? "muted"}>
              {t(RESULT_LABEL[value] ?? value)}
            </StatusPill>
          )
        },
      }),
      col.accessor("error", {
        header: t("失败原因"),
        cell: ({ getValue }) => {
          const value = getValue()
          if (!value) return <span className="text-muted-foreground">—</span>
          return (
            <span className={TRUNCATE_CELL} title={value}>
              {value}
            </span>
          )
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
    ],
    [t],
  )

  const table = useTable({
    features,
    data: rows,
    columns: columns as never,
    state: { columnVisibility },
    getRowId: (r: MailLog) => r.id,
    manualPagination: true,
    rowCount: total,
    onColumnVisibilityChange: setColumnVisibility,
  })

  const hasFilter = countActive(q.applied, FIELDS) > 0

  return (
    <PageShell fill="always">
      <PageHeader
        title={t("邮件日志")}
        description={t("BKK03 邮件发送留痕：成功失败都记。可发一封测试邮件验证发件配置。")}
      />

      <ListBody>
        <QueryBar
          fields={FIELDS}
          value={q.value}
          onChange={q.setValue}
          onSearch={q.submit}
          onReset={q.reset}
          applied={q.applied}
          loading={isFetching}
          viewsStorageKey="qb:pm-mail-log"
          actions={
            <>
              <Can perm="pm:mail:test">
                <Button size="sm" onClick={() => setSheetOpen(true)}>
                  <IconSend className="size-4" />
                  {t("测试发信")}
                </Button>
              </Can>
              <RefreshButton busy={isFetching} onClick={list.onRetry} />
              <DataTableColumnVisibility
                table={table}
                columnLabels={COLUMN_LABELS}
              />
            </>
          }
        />

        <div className="content-scroll:flex content-scroll:min-h-0 content-scroll:flex-1 content-scroll:flex-col">
          <DataTable
            table={table}
            showColumnVisibility={false}
            rows={table.getRowModel().rows}
            columnCount={columns.length}
            columnLabels={COLUMN_LABELS}
            emptyMessage={t("还没有邮件日志")}
            emptyAction={
              hasFilter ? (
                <ResetButton
                  variant="outline"
                  label={t("清除筛选")}
                  onClick={q.reset}
                />
              ) : undefined
            }
            {...list}
            pagination={{
              pageIndex: page - 1,
              pageCount: data?.total_pages ?? 1,
              pageSize: size,
              totalCount: total,
              onPageChange: (i) => patch({ page: i === 0 ? undefined : i + 1 }),
              onPageSizeChange: (s) => patch({ size: s, page: undefined }),
            }}
          />
        </div>
      </ListBody>

      <TestMailSheet open={sheetOpen} onOpenChange={setSheetOpen} />
    </PageShell>
  )
}

/** 「列」下拉里显示的中文名 */
const COLUMN_LABELS: Record<string, string> = {
  biz_type: "业务类型",
  biz_no: "业务单号",
  to_addrs: "收件人",
  subject: "主题",
  result: "结果",
  error: "失败原因",
  created_time: "创建时间",
}

/**
 * 抽取锚点 —— **永不调用**，只为让抽取器看见字面量。
 *
 * 本文件的这些标签表 —— `BIZ_TYPE_LABEL` / `RESULT_LABEL` 这两张表 —— 值都是中文原文，
 * 渲染处用 `t(常量[x])` 翻（同 `_shared/status.tsx` 的 `STATUS_META`）。
 * 但抽取器与 `i18n:check` 只认**字符串字面量**，静态分析看不进 `t(变量)`，
 * 所以在这里再列一遍。加新文案时记得同步，否则 `pnpm i18n:check` 不会提醒漏翻。
 */
export function _i18nExtractionAnchors(t: (k: string) => string) {
  return [t("指令单"), t("报价单"), t("成功"), t("失败")]
}
