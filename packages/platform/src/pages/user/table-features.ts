/*TanStack Table v9 要注册的特性 */
import { tableFeatures, columnOrderingFeature, rowSelectionFeature } from "@tanstack/react-table"

import { listTableFeatures } from "../_shared/list-features"

/** 列表页共用特性（含排序）+ 列顺序 + 行选中 */
export const features = tableFeatures({ ...listTableFeatures, columnOrderingFeature, rowSelectionFeature })
