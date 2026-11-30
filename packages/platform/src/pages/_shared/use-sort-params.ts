import * as React from 'react'
import type { OnChangeFn, SortingState } from '@tanstack/react-table'

/**
 * 排序状态进 URL（服务端排序，单列）。同 `use-column-order` / `use-column-visibility`：
 * 视图状态进 URL 是硬纪律 2，刷新 / 换 tab 回来排序还在。
 *
 * URL 里存 `sort=title:asc` / `sort=title:desc`；无排序（回后端默认 id desc）时**不写**，
 * 地址栏干净 —— 和 `cols` / `hide` 一个口径（默认值不进 URL）。
 */

/** `SortingState` → URL 字符串。空数组（无排序）返回 `undefined`。 */
export function serializeSorting(sorting: SortingState): string | undefined {
  const first = sorting[0]
  if (!first) return undefined
  return `${first.id}:${first.desc ? 'desc' : 'asc'}`
}

/** URL 字符串 → `SortingState`。非法格式容错成空数组（回默认排序，不炸页面）。 */
export function parseSorting(sort: string | undefined): SortingState {
  if (!sort) return []
  const sep = sort.indexOf(':')
  if (sep === -1) return []
  const id = sort.slice(0, sep)
  if (!id) return []
  return [{ id, desc: sort.slice(sep + 1) === 'desc' }]
}

/** 排序状态接 URL：从 search 恢复、改动经 `onSortChange` 写回。 */
export function useUrlSorting(
  sort: string | undefined,
  onSortChange: (next: string | undefined) => void
): [SortingState, OnChangeFn<SortingState>] {
  const state = React.useMemo<SortingState>(() => parseSorting(sort), [sort])

  const setState = React.useCallback<OnChangeFn<SortingState>>(
    (updater) => {
      const next = typeof updater === 'function' ? updater(state) : updater
      onSortChange(serializeSorting(next))
    },
    [state, onSortChange]
  )

  return [state, setState]
}
