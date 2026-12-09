/*TanStack Table v9 要注册的特性 */
import { rowSelectionFeature, tableFeatures } from "@tanstack/react-table"

import { listTableFeatures } from "../_shared/list-features"

/** 列表页共用特性（含排序）+ 行选中（批量删除） */
export const features = tableFeatures({ ...listTableFeatures, rowSelectionFeature })

/** 一进页面就藏起来的列：id（雪花串）不常用 */
export const DEFAULT_HIDDEN_COLUMNS = ["created_time"]
