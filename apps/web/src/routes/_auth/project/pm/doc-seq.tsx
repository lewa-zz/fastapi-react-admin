import { createFileRoute } from "@tanstack/react-router"

import { requirePerm } from "@admin/platform/auth/guards"

/** 页面由 TabOutlet 挂载；这里只声明 staticData / 权限（硬纪律 3） */
export const Route = createFileRoute("/_auth/project/pm/doc-seq")({
  beforeLoad: requirePerm("pm:docseq:list"),
  staticData: { title: "单据编号" },
  component: () => null,
})
