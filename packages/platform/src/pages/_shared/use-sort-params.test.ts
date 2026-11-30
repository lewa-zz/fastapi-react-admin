import { describe, expect, it } from 'vitest'

import { parseSorting, serializeSorting } from './use-sort-params'

describe('serializeSorting', () => {
  it('升序写成 field:asc', () => {
    expect(serializeSorting([{ id: 'title', desc: false }])).toBe('title:asc')
  })

  it('降序写成 field:desc', () => {
    expect(serializeSorting([{ id: 'title', desc: true }])).toBe('title:desc')
  })

  it('无排序写成 undefined，URL 干净（后端按默认 id desc）', () => {
    expect(serializeSorting([])).toBeUndefined()
  })
})

describe('parseSorting', () => {
  it('title:asc 解析成升序', () => {
    expect(parseSorting('title:asc')).toEqual([{ id: 'title', desc: false }])
  })

  it('title:desc 解析成降序', () => {
    expect(parseSorting('title:desc')).toEqual([{ id: 'title', desc: true }])
  })

  it('undefined 解析成空数组', () => {
    expect(parseSorting(undefined)).toEqual([])
  })

  it('非法格式（缺冒号 / 空字段）容错成空数组，不炸页面', () => {
    expect(parseSorting('title')).toEqual([])
    expect(parseSorting(':asc')).toEqual([])
  })
})
