/** @file 报价明细行的「跨页类型」
 *
 * 报入（`pm-quote-in`）与报出（`pm-quote-out`）是两个独立页面、各有自己的 `api.ts`
 * （query key 前缀不同，缓存不能互相串），但它们打的是**同一组后端接口**：
 * `POST/PUT/DELETE /sys/pm/quote/{pk}/items`。行的出网形状也基本一致
 * （报出多一个 `markup_rate`）。
 *
 * 所以弹窗只写一份，类型放在这里：`QuoteItem` 两种都能直接传进 `QuoteItemRecord`
 * （结构类型，多的字段不影响）。纯类型 + 纯函数，不 import React、不 import 任何 api。
 *
 * ## 两列价（M5.2）：材料单价 + 人工单价
 *
 * 一行报价拆成**两列价**，各自可空：
 *
 * - `material_unit_price`（材料单价）/ `labor_unit_price`（人工单价）—— **前端可编辑的
 *   就这两列**。留空由后端回落：材料行回落材料主数据的报入价、工作量行回落工作量
 *   主数据的报入价、另一列按 0 计。
 * - `unit_price`（综合单价 = 材料 + 人工）、`amount`（金额）—— **后端算完下发**，
 *   前端只读，永远不要往 body 里写（后端 `_sum_unit_price` 会覆盖，传了也是白传）。
 *
 * 所以 `QuoteItemRecord` 仍带着 `unit_price`（列表 / 详情 / 合计要读它），
 * 但两个 body 类型里**没有**它 —— 让「编辑弹窗不发综合价」变成类型层面的事实，
 * 而不是一条注释里的纪律。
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
  /** 材料单价（可空） */
  material_unit_price: Decimalish
  /** 人工单价（可空） */
  labor_unit_price: Decimalish
  /** 综合单价 = 材料 + 人工，**后端算的下发值**，只读 */
  unit_price: Decimalish
}

/**
 * 加行 body（后端 `AddPmQuoteItemParam`）。
 *
 * - 给了 `material_id` / `work_item_id` → **快照由后端从主数据带出**，
 *   body 里的 `name` / `spec` / `brand` / `unit` 会被忽略（别指望改得动）
 * - 都没给（纯手动）→ 用 `name` / `spec` / `brand` / `unit`
 * - `qty` / 两列价是**字符串**下发：雪花无关，但 14 位小数的金额经
 *   JS 的 `number` 走一趟就会丢精度，和 id 一个道理
 * - 两列价**留空 = 不传**：后端按「材料行回落材料报入价 / 工作量行回落工作量报入价 /
 *   另一列按 0」补齐。综合价与金额后端重算，这里没有那个字段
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
  material_unit_price?: string | null
  labor_unit_price?: string | null
}

/**
 * 改行 body（后端 `UpdatePmQuoteItemParam`）。
 *
 * ⚠️ 后端语义是「**None = 不改**」，不是「置空」—— 所以清空一个可选字段必须发
 * **空字符串**（`""`），发 `null` 等于什么都没做。`qty` / 两列价是 `Decimal`，
 * 空串会 422，所以这三个只能「不改」（想清掉价格只能改类型 / 删行重加）。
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
  material_unit_price?: string | null
  labor_unit_price?: string | null
}

/** `12.5000` / `12.5` / `null` → `12.5` / `12.5` / `''`；不是数字当空 */
export function decimalText(value: Decimalish): string {
  if (value === null || value === '') return ''
  const n = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(n) ? String(n) : ''
}

/**
 * 两列价的**改行差量**：只把「填了 + 真的变了」的那一列放进 body。
 *
 * 规则来自后端（`UpdatePmQuoteItemParam`）：`null = 不改`；两列都是 `Decimal`，
 * 空串会 422 —— 所以**空输入框等于不传**，不是「清成空」。「变没变」按
 * `decimalText` 归一后比（`12.5000` 和 `12.5` 是同一个数，不该写一条价格历史）。
 *
 * 综合价 `unit_price` 故意不在这里：后端按两列之和重算并覆盖，前端传了也是白传。
 */
export function pricePatch(
  edited: { material: string; labor: string },
  original: { material: Decimalish; labor: Decimalish },
): Pick<UpdateQuoteItemBody, 'material_unit_price' | 'labor_unit_price'> {
  const out: Pick<UpdateQuoteItemBody, 'material_unit_price' | 'labor_unit_price'> = {}
  const material = edited.material.trim()
  const labor = edited.labor.trim()
  // 比的是**归一之后**的值：输入框回显的是 `decimalText` 的结果，但用户重打成
  // `12.5000` 时两边字符串不同、数值相同 —— 只比字符串会白发一次「没变」的价
  if (material && decimalText(material) !== decimalText(original.material)) {
    out.material_unit_price = material
  }
  if (labor && decimalText(labor) !== decimalText(original.labor)) out.labor_unit_price = labor
  return out
}

/**
 * 输入框里的值 → 改价时**实际生效**的值：有字就用它，空了回落原值。
 *
 * 为什么不是「空 = 0」：空在接口语义里是「不改」，表格里的综合价必须和保存后的结果
 * 一致 —— 用户删掉材料价那一格，页面显示 100、保存后变 130 是最坏的一种错。
 */
export function editedOrOriginal(edited: string | undefined, original: Decimalish): Decimalish {
  const text = (edited ?? '').trim()
  return text ? text : original
}

/**
 * 综合价 = 材料 + 人工的展示文本（两列都空 → `null`，调用处画「—」）。
 *
 * 只用于**只读展示**：真值以后端重算下发的 `unit_price` 为准。改行弹窗用 2 位
 * （输入时看个大概），表格里用 4 位和其它金额列对齐。
 */
export function combinedPriceText(
  material: Decimalish,
  labor: Decimalish,
  digits = 2,
): string | null {
  const num = (v: Decimalish) => {
    if (v === null || v === '') return null
    const n = typeof v === 'number' ? v : Number(v)
    return Number.isFinite(n) ? n : null
  }
  const m = num(material)
  const l = num(labor)
  if (m === null && l === null) return null
  return ((m ?? 0) + (l ?? 0)).toFixed(digits)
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
