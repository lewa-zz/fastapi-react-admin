/*TanStack Table v9 要注册的特性 */
import { rowSelectionFeature, tableFeatures } from '@tanstack/react-table'

import { listTableFeatures } from '../_shared/list-features'

/**
 * 与其他列表页同一套基础特性（含排序）+ 行选中（批量下线）。
 *
 * 这里**依然**是 `manualPagination` —— 虽然数据是前端全量持有的，
 * 但分页游标在 URL 里（硬纪律 2），由页面自己 slice；
 * 注册客户端分页模型会和 URL 里的 page 打架，出现「翻页两次才动一页」。
 *
 * 排序同样是**手动**（`manualSorting`）：筛选/排序都在 `filtered` 那个
 * useMemo 里自己排，不注册客户端排序行模型。
 */
export const features = tableFeatures({ ...listTableFeatures, rowSelectionFeature })
