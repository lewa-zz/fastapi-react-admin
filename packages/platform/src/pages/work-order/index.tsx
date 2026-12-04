/*工单任务列表页：发起审批 + 看审批状态 */
import * as React from "react"
import { useTranslation } from "react-i18next"
import { useQuery } from "@tanstack/react-query"
import { useTable } from "@tanstack/react-table"
import { IconPlus } from "@tabler/icons-react"

import { Button } from "@admin/ui/components/button"
import { DataTable } from "@admin/ui/components/data-table"

import { Can } from "../../auth/can"
import { PageHeader } from "../../shell/page-header"
import { ListBody, PageShell } from "../_shared/page-shell"
import { RefreshButton } from "../_shared/filters"
import { listState } from "../_shared/list-query"
import { DEFAULT_PAGE_SIZE } from "../_shared/pagination"
import { useUrlSorting } from "../_shared/use-sort-params"
import { workOrdersQuery, type WorkOrderListParams } from "./api"
import { buildColumns, COLUMN_LABELS } from "./columns"
import { WorkOrderFormSheet } from "./form"
import { features } from "./table-features"

export type WorkOrderPageSearch = {
  page?: number
  size?: number
  /** 排序 `字段:asc|desc`；不写 = 后端默认 id desc */
  sort?: string
}

/**
 * 工单任务。router-独立（硬纪律 1）：search 只从 props 进、改动经 `onSearchChange` 出。
 * 列表只有分页、没有筛选（字段少），筛选键进 URL 只留 page/size（硬纪律 2）。
 */
export function WorkOrderPage({
  search = {},
  onSearchChange,
}: {
  search?: WorkOrderPageSearch
  onSearchChange?: (next: WorkOrderPageSearch) => void
}) {
  const { t } = useTranslation()
  const page = search.page ?? 1
  const size = search.size ?? DEFAULT_PAGE_SIZE

  const [sheetOpen, setSheetOpen] = React.useState(false)

  // 排序状态进 URL（硬纪律 2）；无排序时 order_by/order 不传，后端按默认 id desc
  const [sorting, setSorting] = useUrlSorting(
    search.sort,
    (s) => onSearchChange?.({ ...search, sort: s })
  )
  const firstSort = sorting[0]
  const orderBy = firstSort?.id
  const order = firstSort ? (firstSort.desc ? "desc" : "asc") : undefined

  const listQuery = useQuery(
    workOrdersQuery({ page, size, order_by: orderBy, order } as WorkOrderListParams)
  )
  const { data, isFetching } = listQuery
  // loading / busy / error / onRetry 一次摊开 —— 接口挂了显示错误块，不是「暂无数据」（硬纪律 9）
  const list = listState(listQuery)
  const rows = data?.items ?? []
  const total = data?.total ?? 0

  const columns = React.useMemo(() => buildColumns(t), [t])

  const table = useTable({
    features,
    data: rows,
    columns: columns as never,
    getRowId: (row) => row.id,
    manualPagination: true,
    manualSorting: true,
    rowCount: total,
    state: { sorting },
    onSortingChange: setSorting,
  })

  return (
    <PageShell fill="always">
      <PageHeader
        title={t("工单任务")}
        description={t("发起工单并走审批：直属主管审批，通过后状态写回。")}
      />

      <ListBody>
        <div className="content-scroll:flex content-scroll:min-h-0 content-scroll:flex-1 content-scroll:flex-col">
          <DataTable
            table={table}
            rows={table.getRowModel().rows}
            columnCount={columns.length}
            columnLabels={COLUMN_LABELS}
            emptyMessage={t("还没有工单")}
            {...list}
            pagination={{
              pageIndex: page - 1,
              pageCount: data?.total_pages ?? 1,
              pageSize: size,
              selectedCount: 0,
              totalCount: total,
              onPageChange: (i) =>
                onSearchChange?.({
                  ...search,
                  page: i === 0 ? undefined : i + 1,
                }),
              onPageSizeChange: (s) =>
                onSearchChange?.({ ...search, size: s, page: undefined }),
            }}
            actions={
              <>
                <Can perm="workorder:add">
                  <Button size="sm" onClick={() => setSheetOpen(true)}>
                    <IconPlus className="size-4" />
                    {t("发起工单")}
                  </Button>
                </Can>
                <RefreshButton busy={isFetching} onClick={list.onRetry} />
              </>
            }
          />
        </div>
      </ListBody>

      <WorkOrderFormSheet open={sheetOpen} onOpenChange={setSheetOpen} />
    </PageShell>
  )
}
