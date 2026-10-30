import { describe, expect, it } from 'vitest'
import { hash, pageNumbers } from './lib'

describe('pageNumbers', () => {
  it('lists every page when there are few', () => {
    expect(pageNumbers(0, 5)).toEqual([0, 1, 2, 3, 4])
  })

  it('collapses gaps with null', () => {
    expect(pageNumbers(10, 28)).toEqual([0, null, 9, 10, 11, null, 27])
    expect(pageNumbers(0, 28)).toEqual([0, 1, null, 27])
  })
})

describe('hash', () => {
  it('is stable and non-negative', () => {
    expect(hash('a@example.com')).toBe(hash('a@example.com'))
    expect(hash('x'.repeat(500))).toBeGreaterThanOrEqual(0)
  })
})
