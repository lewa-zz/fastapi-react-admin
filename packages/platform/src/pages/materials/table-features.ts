/*TanStack Table v9 要注册的特性 */
import { rowSelectionFeature, tableFeatures } from "@tanstack/react-table"

import { listTableFeatures } from "../_shared/list-features"

/** 列表页共用特性（含排序）+ 行选中（批量删除） */
export const features = tableFeatures({ ...listTableFeatures, rowSelectionFeature })

/**
 * 一进页面就藏起来的列。
 *
 * 21 列铺满要横着滚三轮，而 `id`（雪花串）/ `created_time` / `updated_time`
 * 是最不常看的三列 —— 默认藏起来，要看在「列」下拉里勾回来。
 * 状态只活在组件里（不写 URL）：本页 search schema 只有筛选与分页，
 * 而这三列的默认隐藏值必须**始终**成立，写进 URL 反而要额外维护「默认值 vs 显式显示」。
 */
export const DEFAULT_HIDDEN_COLUMNS = ["id", "created_time", "updated_time"]
