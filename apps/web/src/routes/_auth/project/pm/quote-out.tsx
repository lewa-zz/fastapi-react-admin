import { createFileRoute } from "@tanstack/react-router"
import { z } from "zod"

import { requirePerm } from "@admin/platform/auth/guards"

const searchSchema = z.object({
  page: z.coerce.number().int().min(1).optional(),
  size: z.coerce.number().int().min(1).optional(),
  /** 摆开但还没填值的格子 */
  f: z.string().optional(),
  dc: z.string().optional(),
  pack: z.string().optional(),
  status: z.string().optional(),
  search: z.string().optional(),
})

/** 页面由 TabOutlet 挂载；这里只声明 search schema / staticData / 权限（硬纪律 3） */
export const Route = createFileRoute("/_auth/project/pm/quote-out")({
  validateSearch: searchSchema,
  beforeLoad: requirePerm("pm:quote:list"),
  staticData: { title: "报出报价" },
  component: () => null,
})
