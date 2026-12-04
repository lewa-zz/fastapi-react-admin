import * as React from 'react'
import { IconArrowDown, IconArrowUp, IconSelector } from '@tabler/icons-react'

/**
 * 可点击排序表头。三态：升 → 降 → 无（回后端默认）。
 *
 * 列定义里把 `header: t("标题")` 换成
 * `header: ({ column }: any) => <SortableHeader column={column}>{t("标题")}</SortableHeader>`。
 *
 * `column` 用 `any` 而不是 TanStack 的泛型 —— 各页的 `createColumnHelper<typeof features, T>()`
 * 泛型互不相同，硬拿泛型串起来会掉进 v9 的类型方差坑（同 `select-column.tsx`）。
 */
export function SortableHeader({ column, children }: { column: any; children: React.ReactNode }) {
  const sorted = column.getIsSorted()
  return (
    <button
      type="button"
      className="flex items-center gap-1 hover:text-foreground"
      onClick={column.getToggleSortingHandler()}
    >
      {children}
      {sorted === 'asc' ? (
        <IconArrowUp className="size-3.5" aria-label="升序" />
      ) : sorted === 'desc' ? (
        <IconArrowDown className="size-3.5" aria-label="降序" />
      ) : (
        <IconSelector className="size-3.5 text-muted-foreground" aria-label="未排序" />
      )}
    </button>
  )
}
