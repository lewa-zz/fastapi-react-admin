/*TanStack Table v9 要注册的特性 */
import { tableFeatures } from "@tanstack/react-table"

import { listTableFeatures } from "../_shared/list-features"

/** 列表页共用特性（含排序）。收件箱无批量动作，不注册 rowSelection */
export const features = tableFeatures({ ...listTableFeatures })
