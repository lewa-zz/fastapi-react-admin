import {
  columnVisibilityFeature,
  rowPaginationFeature,
  rowSortingFeature,
} from '@tanstack/react-table'

/**
 * 列表页共用的基础特性：列显隐 + 分页 + 排序。
 *
 * 三者都在**服务端**做（`manualPagination` + `manualSorting`），所以这里
 * 只注册客户端状态管理的特性，不注册 `filteredRowModel` / `sortedRowModel` /
 * `paginatedRowModel` 那类客户端行模型 —— 客户端再排/筛一遍会造成
 * 「只作用当前页」的错觉。
 *
 * 之前每个页面的 `table-features.ts` 各自写一遍这三个（还都漏了排序，
 * 因为后端没有 sort 入参）。现在后端排序入参打通了，收成这一份共用件：
 * 需要批量操作的页面自己叠加 `rowSelectionFeature`，需要拖拽列顺序的叠加
 * `columnOrderingFeature`（用 spread，见 `user/table-features.ts`）。
 */
export const listTableFeatures = {
  columnVisibilityFeature,
  rowPaginationFeature,
  rowSortingFeature,
}
