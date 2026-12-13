/** @file 报价明细表的「两列价」单元格 —— 报入 / 报出两个详情抽屉共用
 *
 * 一行报价有两个可编辑的价（材料单价 / 人工单价），整表却塞不下三列数字：
 * 报出单那张表本来就有十来列，再加两列会把表格挤成横向滚动，而详情抽屉是
 * `max-w-3xl` / `max-w-4xl` 的固定宽度。所以**一个价列里叠两行小字**：
 * 材料价在上、人工价在下，各自带一个两字前缀（材料 / 人工）——
 * 只靠位置分不出哪个是哪个，而「单价 12.5」下面再写一行「3」不说明白是什么。
 *
 * 三个价要同时看得清（验收口径）：两列价在这个组件里，综合价（后端算的
 * `unit_price`）单独一列加粗，见下面的 `CombinedPrice`。
 */
import { useTranslation } from "react-i18next"

import { EmptyCell } from "../_shared/cells"
import { type Decimalish } from "./quote-item-types"

/** `12.5000` → `12.5000`；空 / 非数字 → `null`（由调用处决定画什么） */
function toFixed4(value: Decimalish): string | null {
  if (value === null || value === "") return null
  const n = typeof value === "number" ? value : Number(value)
  return Number.isFinite(n) ? n.toFixed(4) : null
}

/** `3.5` → `3.50%`；空 → `null` */
function toPercent(value: Decimalish): string | null {
  if (value === null || value === "") return null
  const n = typeof value === "number" ? value : Number(value)
  return Number.isFinite(n) ? `${n.toFixed(2)}%` : null
}

/**
 * 两列价：材料在上、人工在下。
 *
 * `format="percent"` 给报出单的「加价率」列用 —— 加价率空 = **未配置**
 * （不是 0%，后端存的就是 NULL），所以那一路要写出来，别让人以为按 0% 算过。
 */
export function PricePair({
  material,
  labor,
  format = "price",
}: {
  material: Decimalish
  labor: Decimalish
  format?: "price" | "percent"
}) {
  const { t } = useTranslation()
  const asPercent = format === "percent"
  const fmt = asPercent ? toPercent : toFixed4

  const cell = (value: Decimalish) => {
    const text = fmt(value)
    if (text !== null) return <span className="tabular-nums">{text}</span>
    if (asPercent) return <span className="text-amber-600">{t("未配置")}</span>
    return <EmptyCell />
  }

  return (
    <div className="space-y-0.5">
      {[
        [t("材料"), material] as const,
        [t("人工"), labor] as const,
      ].map(([label, value]) => (
        <div key={label} className="flex items-baseline justify-end gap-1 whitespace-nowrap">
          <span className="text-xs text-muted-foreground">{label}</span>
          {cell(value)}
        </div>
      ))}
    </div>
  )
}

/** 综合价（材料 + 人工，后端算）：单独一列、加粗 —— 它是真正参与金额的那个数 */
export function CombinedPrice({ value }: { value: Decimalish }) {
  const text = toFixed4(value)
  if (text === null) return <EmptyCell />
  return <span className="font-medium tabular-nums">{text}</span>
}
