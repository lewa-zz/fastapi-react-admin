import { describe, expect, it } from 'vitest'

import {
  combinedPriceText,
  decimalText,
  editedOrOriginal,
  pricePatch,
  sumAmount,
  type UpdateQuoteItemBody,
} from './quote-item-types'

/**
 * 两列价（材料单价 / 人工单价）的差量与只读综合价。
 *
 * 这些规则是**对着后端写死的**（`quote_service.update_item` /
 * `quote_out_service.update_items`），而且错法全是静默的：
 *
 * - 发了没变的价 → 报出单多一条价格历史 + 行被标「已改价」（没人看得出是误报）
 * - 发了空串 → `Decimal` 解析 422（弹窗里长出一句看不懂的报错）
 * - 传了 `unit_price` → 后端按两列和覆盖，看起来「保存成功、价格没变」
 * - 综合价按「空 = 0」算 → 表格显示 100，保存后是 130
 */
describe('pricePatch', () => {
  const original = { material: '12.5000', labor: '3.5000' }

  it('只改材料价就只发材料价那一列', () => {
    expect(pricePatch({ material: '20', labor: '3.5' }, original)).toEqual({ material_unit_price: '20' })
  })

  it('只改人工价就只发人工价那一列', () => {
    expect(pricePatch({ material: '12.5', labor: '8' }, original)).toEqual({ labor_unit_price: '8' })
  })

  it('两列都改就都发', () => {
    expect(pricePatch({ material: '20', labor: '8' }, original)).toEqual({
      material_unit_price: '20',
      labor_unit_price: '8',
    })
  })

  it('一个都没改 → 空差量（调用方据此直接关弹窗，不发请求）', () => {
    expect(pricePatch({ material: '12.5', labor: '3.5' }, original)).toEqual({})
  })

  it('归一后同一个数不算改 —— `12.5000` 和 `12.5` 不该写一条价格历史', () => {
    expect(pricePatch({ material: '12.5000', labor: '3.5000' }, original)).toEqual({})
  })

  it('空 / 只有空格 = 不传（Decimal 收空串直接 422，不是「清成空」）', () => {
    expect(pricePatch({ material: '   ', labor: '' }, original)).toEqual({})
  })

  it('原值为空的那一列，填了就发（材料行补人工价）', () => {
    expect(pricePatch({ material: '12.5', labor: '5' }, { material: '12.5', labor: null })).toEqual({
      labor_unit_price: '5',
    })
  })

  it('🔴 差量里永远没有综合价：只有两列价的两个键', () => {
    const patch: UpdateQuoteItemBody = { name: '随手改个名', ...pricePatch({ material: '20', labor: '8' }, original) }
    expect(Object.keys(patch).sort()).toEqual(['labor_unit_price', 'material_unit_price', 'name'])
    expect('unit_price' in patch).toBe(false)
  })
})

describe('editedOrOriginal', () => {
  it('没编辑 / 清空 → 回落原值（空在接口里是「不改」，不是 0）', () => {
    expect(editedOrOriginal(undefined, '12.5')).toBe('12.5')
    expect(editedOrOriginal('', null)).toBe(null)
    expect(editedOrOriginal('  ', '3.5')).toBe('3.5')
  })

  it('填了就用填的值', () => {
    expect(editedOrOriginal('20', '12.5')).toBe('20')
  })
})

describe('combinedPriceText', () => {
  it('默认两位小数（改行弹窗的只读综合价）', () => {
    expect(combinedPriceText('12.5', '3')).toBe('15.50')
  })

  it('四位小数（明细表里和其它金额列对齐）', () => {
    expect(combinedPriceText('12.5000', '3.0000', 4)).toBe('15.5000')
  })

  it('一列为空按另一列算（后端 `_sum_unit_price` 同一个口径）', () => {
    expect(combinedPriceText('12.5', null)).toBe('12.50')
    expect(combinedPriceText(null, '3')).toBe('3.00')
  })

  it('两列都空 → null（画「—」，不是 0.00）', () => {
    expect(combinedPriceText(null, null)).toBe(null)
    expect(combinedPriceText('', '')).toBe(null)
  })

  it('不是数字的输入当空，不会算出 NaN', () => {
    expect(combinedPriceText('abc', '3')).toBe('3.00')
  })
})

describe('decimalText / sumAmount（回归）', () => {
  it('小数归一：`12.5000` → `12.5`，空 → 空串', () => {
    expect(decimalText('12.5000')).toBe('12.5')
    expect(decimalText(12.5)).toBe('12.5')
    expect(decimalText(null)).toBe('')
  })

  it('合计只加得出来的金额', () => {
    expect(sumAmount([{ amount: '10.5' }, { amount: null }, { amount: 4 }])).toBe(14.5)
  })
})
