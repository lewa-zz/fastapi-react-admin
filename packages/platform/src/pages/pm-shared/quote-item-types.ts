/** @file 报价明细行的「跨页类型」
 *
 * 报入（`pm-quote-in`）与报出（`pm-quote-out`）是两个独立页面、各有自己的 `api.ts`
 * （query key 前缀不同，缓存不能互相串），但它们打的是**同一组后端接口**：
 * `POST/PUT/DELETE /sys/pm/quote/{pk}/items`。行的出网形状也基本一致
 * （报出多一个 `markup_rate`）。
 *
 * 所以弹窗只写一份，类型放在这里：`QuoteItem` 两种都能直接传进 `QuoteItemRecord`
 * （结构类型，多的字段不影响）。纯类型 + 纯函数，不 import React、不 import 任何 api。
 */

/** 数量 / 金额的出网形态（`Numeric(14,4)` + `Decimal`，可能是字符串） */
export type Decimalish = number | string | null

/**
 * 弹窗与行操作要用到的那几列。
 *
 * 刻意**不**写 `amount` / `markup_rate` / `match_state` —— 那些是渲染用的，
 * 各个页面自己知道怎么画；这里只列「加行 / 改行」真正读写的字段。
 */
export type QuoteItemRecord = {
  id: string
  item_type: string | null
  material_id: string | null
  work_item_id: string | null
  code_snapshot: string | null
  name_snapshot: string
  spec_snapshot: string | null
  brand_snapshot: string | null
  unit: string | null
  qty: Decimalish
  unit_price: Decimalish
}

/**
 * 加行 body（后端 `AddPmQuoteItemParam`）。
 *
 * - 给了 `material_id` / `work_item_id` → **快照由后端从主数据带出**，
 *   body 里的 `name` / `spec` / `brand` / `unit` 会被忽略（别指望改得动）
 * - 都没给（纯手动）→ 用 `name` / `spec` / `brand` / `unit`
 * - `qty` / `unit_price` 是**字符串**下发：雪花无关，但 14 位小数的金额经
 *   JS 的 `number` 走一趟就会丢精度，和 id 一个道理
 */
export type AddQuoteItemBody = {
  item_type?: string | null
  material_id?: string | null
  work_item_id?: string | null
  name?: string | null
  spec?: string | null
  brand?: string | null
  unit?: string | null
  qty?: string | null
  unit_price?: string | null
}

/**
 * 改行 body（后端 `UpdatePmQuoteItemParam`）。
 *
 * ⚠️ 后端语义是「**None = 不改**」，不是「置空」—— 所以清空一个可选字段必须发
 * **空字符串**（`""`），发 `null` 等于什么都没做。`qty` / `unit_price` 是 `Decimal`，
 * 空串会 422，所以这两个只能「不改」。
 *
 * `item_type` 同理走空串：`MATERIAL` / `WORK` 是「设成这个类型」，`""` 是
 * 「改成待确认」（后端此时会把这个行上的 `material_id` / `work_item_id` 一并清掉）。
 * ⚠️ 只改类型**不换主数据** —— 后端在 `item_type` 为 `MATERIAL`/`WORK` 时保留原有
 * 关联，所以「材料行改成工作量」不会自动指向另一条工作量主数据，它只是换了归属。
 */
export type UpdateQuoteItemBody = {
  item_type?: string | null
  name?: string | null
  spec?: string | null
  brand?: string | null
  unit?: string | null
  qty?: string | null
  unit_price?: string | null
}

/** `12.5000` / `12.5` / `null` → `12.5` / `12.5` / `''`；不是数字当空 */
export function decimalText(value: Decimalish): string {
  if (value === null || value === '') return ''
  const n = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(n) ? String(n) : ''
}

/** 行金额求和（`amount` 缺失 / 非数字的行按 0 计）。页头的「合计」用它，跟着加删改实时变 */
export function sumAmount(rows: { amount: Decimalish }[]): number {
  let total = 0
  for (const r of rows) {
    const n = typeof r.amount === 'number' ? r.amount : Number(r.amount)
    if (Number.isFinite(n)) total += n
  }
  return total
}
