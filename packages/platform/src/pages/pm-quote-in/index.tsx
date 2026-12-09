/*页面本体：QueryBar + DataTable + listState（报入报价单列表）*/
import * as React from "react"
import { useTranslation } from "react-i18next"
import {
  useTable,
  type ColumnVisibilityState,
  type RowSelectionState,
} from "@tanstack/react-table"
import { useQuery } from "@tanstack/react-query"
import { IconPlus } from "@tabler/icons-react"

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
import { ConfirmDialog } from "../../shell/confirm-dialog"
import { PageHeader } from "../../shell/page-header"
import { ListBody, PageShell } from "../_shared/page-shell"
import { BulkBar, RefreshButton, ResetButton } from "../_shared/filters"
import { listState } from "../_shared/list-query"
import { useUrlSorting } from "../_shared/use-sort-params"
import { DEFAULT_PAGE_SIZE } from "../_shared/pagination"
import { useQuerySearch } from "../_shared/use-query-search"
import {
  quoteKeys,
  quotesQuery,
  useDeleteQuotes,
  type Quote,
  type QuoteListParams,
} from "./api"
import { COLUMN_LABELS, buildColumns } from "./columns"
import { DC_OPTIONS, PACK_OPTIONS, QuoteFormSheet } from "./form"
import { QuoteDetailSheet } from "./detail-sheet"
import { DEFAULT_HIDDEN_COLUMNS, features } from "./table-features"

const STATUS_OPTIONS = [
  { value: "DRAFT", label: "草稿" },
  { value: "CONFIRMED", label: "已确认" },
  { value: "SENT", label: "已发送" },
  { value: "CLOSED", label: "已归档" },
]

const FIELDS: FilterField[] = [
  {
    key: "search",
    label: "搜索",
    type: "text",
    group: "基本信息",
    defaultVisible: true,
    placeholder: "编号 / 对方编号 / 备注",
  },
  {
    key: "dc",
    label: "楼栋",
    type: "select",
    group: "基本信息",
    defaultVisible: true,
    options: DC_OPTIONS.map((o) => ({ value: o.value, label: o.label })),
  },
  {
    key: "pack",
    label: "标段",
    type: "select",
    group: "基本信息",
    defaultVisible: true,
    options: PACK_OPTIONS.map((o) => ({ value: o.value, label: o.label })),
  },
  {
    key: "status",
    label: "状态",
    type: "select",
    group: "状态",
    defaultVisible: true,
    options: STATUS_OPTIONS,
  },
]

export type QuotePageSearch = {
  page?: number
  size?: number
  sort?: string
  f?: string
  dc?: string
  pack?: string
  status?: string
  search?: string
}

export function QuotePage({
  search = {},
  onSearchChange,
}: {
  search?: QuotePageSearch
  onSearchChange?: (next: QuotePageSearch) => void
}) {
  const { t } = useTranslation()
  const page = search.page ?? 1
  const size = search.size ?? DEFAULT_PAGE_SIZE

  const [rowSelection, setRowSelection] = React.useState<RowSelectionState>({})
  const [columnVisibility, setColumnVisibility] = React.useState<ColumnVisibilityState>(() =>
    Object.fromEntries(DEFAULT_HIDDEN_COLUMNS.map((id) => [id, false])),
  )

  const [sorting, setSorting] = useUrlSorting(search.sort, (s) => onSearchChange?.({ ...search, sort: s }))
  const firstSort = sorting[0]
  const orderBy = firstSort?.id
  const order = firstSort ? (firstSort.desc ? "desc" : "asc") : undefined

  const patch = React.useCallback(
    (next: Partial<QuotePageSearch>) => {
      setRowSelection({})
      onSearchChange?.({ ...search, ...next })
    },
    [onSearchChange, search],
  )

  const q = useQuerySearch({ fields: FIELDS, search, onSearchChange, refreshKey: quoteKeys.all })
  const submitQuery = React.useCallback(
    (v: Parameters<typeof q.submit>[0]) => {
      setRowSelection({})
      q.submit(v)
    },
    [q],
  )
  const clearFilters = React.useCallback(() => {
    setRowSelection({})
    q.reset()
  }, [q])

  const listQuery = useQuery(
    quotesQuery({ page, size, direction: "IN", ...q.params, order_by: orderBy, order } as QuoteListParams),
  )
  const { data, isFetching } = listQuery
  const list = listState(listQuery, { onBeforeRefetch: () => setRowSelection({}) })
  const rows = data?.items ?? []
  const total = data?.total ?? 0

  const [sheetOpen, setSheetOpen] = React.useState(false)
  const [editing, setEditing] = React.useState<Quote | null>(null)
  const [viewing, setViewing] = React.useState<Quote | null>(null)
  const [detailOpen, setDetailOpen] = React.useState(false)
  const [pendingDelete, setPendingDelete] = React.useState<Quote | null>(null)
  const [bulkOpen, setBulkOpen] = React.useState(false)
  const del = useDeleteQuotes()

  const columns = React.useMemo(
    () =>
      buildColumns(
        (r) => {
          setViewing(r)
          setDetailOpen(true)
        },
        (r) => {
          setEditing(r)
          setSheetOpen(true)
        },
        setPendingDelete,
        t,
      ),
    [t],
  )

  const table = useTable({
    features,
    data: rows,
    columns: columns as never,
    state: { columnVisibility, rowSelection, sorting },
    getRowId: (row) => row.id,
    manualPagination: true,
    manualSorting: true,
    rowCount: total,
    onColumnVisibilityChange: setColumnVisibility,
    onSortingChange: setSorting,
    onRowSelectionChange: setRowSelection,
  })

  const selectedIds = Object.keys(rowSelection).filter((k) => rowSelection[k])
  const hasFilter = countActive(q.applied, FIELDS) > 0

  return (
    <PageShell fill="always">
      <PageHeader
        title={t("报入报价")}
        description={t("分包报入报价单：上传解析 → 四态匹配确认 → 落库。确认后才改材料价并写入价格历史。")}
      />

      <ListBody>
        <QueryBar
          fields={FIELDS}
          value={q.value}
          onChange={q.setValue}
          onSearch={submitQuery}
          onReset={clearFilters}
          applied={q.applied}
          loading={isFetching}
          viewsStorageKey="qb:pm-quote-in"
          actions={
            <>
              <Can perm="pm:quote:add">
                <Button
                  size="sm"
                  onClick={() => {
                    setEditing(null)
                    setSheetOpen(true)
                  }}
                >
                  <IconPlus className="size-4" />
                  {t("发起报入报价")}
                </Button>
              </Can>
              <RefreshButton busy={isFetching} onClick={list.onRetry} />
              <DataTableColumnVisibility table={table} columnLabels={COLUMN_LABELS} />
              <Can perm="pm:quote:del">
                <BulkBar count={selectedIds.length} pending={del.isPending} onDelete={() => setBulkOpen(true)} />
              </Can>
            </>
          }
        />

        <div className="content-scroll:flex content-scroll:min-h-0 content-scroll:flex-1 content-scroll:flex-col">
          <DataTable
            table={table}
            showColumnVisibility={false}
            stickyActions
            rows={table.getRowModel().rows}
            columnCount={columns.length}
            columnLabels={COLUMN_LABELS}
            emptyMessage={t("还没有报入报价单")}
            emptyAction={
              hasFilter ? <ResetButton variant="outline" label={t("清除筛选")} onClick={clearFilters} /> : undefined
            }
            {...list}
            pagination={{
              pageIndex: page - 1,
              pageCount: data?.total_pages ?? 1,
              pageSize: size,
              selectedCount: selectedIds.length,
              totalCount: total,
              onPageChange: (i) => patch({ page: i === 0 ? undefined : i + 1 }),
              onPageSizeChange: (s) => patch({ size: s, page: undefined }),
            }}
          />
        </div>
      </ListBody>

      <QuoteFormSheet open={sheetOpen} onOpenChange={setSheetOpen} editing={editing} />

      <QuoteDetailSheet open={detailOpen} onOpenChange={setDetailOpen} quote={viewing} />

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(o) => !o && setPendingDelete(null)}
        title={t("删除报价单")}
        description={pendingDelete ? t("确定删除「{{name}}」吗？", { name: pendingDelete.quote_no }) : ""}
        confirmText={t("删除")}
        destructive
        pending={del.isPending}
        onConfirm={async () => {
          if (!pendingDelete) return
          try {
            await del.mutateAsync([pendingDelete.id])
          } finally {
            setPendingDelete(null)
          }
        }}
      />
      <ConfirmDialog
        open={bulkOpen}
        onOpenChange={(o) => !o && setBulkOpen(false)}
        title={t("批量删除报价单")}
        description={t("确定删除选中的 {{n}} 条报价单吗？", { n: selectedIds.length })}
        confirmText={t("删除")}
        destructive
        pending={del.isPending}
        onConfirm={async () => {
          try {
            await del.mutateAsync(selectedIds)
            setRowSelection({})
          } finally {
            setBulkOpen(false)
          }
        }}
      />
    </PageShell>
  )
}
