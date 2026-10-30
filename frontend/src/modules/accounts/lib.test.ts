import { describe, expect, it } from 'vitest'
import { actionLabel, hash, pageNumbers, platformOf } from './lib'

describe('pageNumbers', () => {
  it('lists every page when there are few', () => {
    expect(pageNumbers(0, 5)).toEqual([0, 1, 2, 3, 4])
  })

  it('collapses gaps with null', () => {
    expect(pageNumbers(10, 28)).toEqual([0, null, 9, 10, 11, null, 27])
    expect(pageNumbers(0, 28)).toEqual([0, 1, null, 27])
  })
})

describe('platformOf', () => {
  it('keeps accounts of a removed plugin visible, without links or actions', () => {
    const p = platformOf([], 'gone')
    expect(p).toMatchObject({ key: 'gone', label: 'gone', url: '', billing_url: '', actions: [] })
  })
})

describe('actionLabel', () => {
  const action = { id: 'check', labels: { vi: 'Kiểm tra', en: 'Check' } }

  it('falls back from region to language to English to the id', () => {
    expect(actionLabel(action, 'vi')).toBe('Kiểm tra')
    expect(actionLabel(action, 'vi-VN')).toBe('Kiểm tra')
    expect(actionLabel(action, 'zh')).toBe('Check')
    expect(actionLabel({ id: 'check', labels: {} }, 'vi')).toBe('check')
  })
})

describe('hash', () => {
  it('is stable and non-negative', () => {
    expect(hash('a@example.com')).toBe(hash('a@example.com'))
    expect(hash('x'.repeat(500))).toBeGreaterThanOrEqual(0)
  })
})
