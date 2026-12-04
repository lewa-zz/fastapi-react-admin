/*TanStack Table v9 要注册的特性 */
import { tableFeatures } from "@tanstack/react-table"

import { listTableFeatures } from "../_shared/list-features"

/** 列表页共用特性（列显隐 + 分页 + 排序，都在服务端）。工单无批量动作，不叠加 rowSelection */
export const features = tableFeatures(listTableFeatures)
