import { describe, expect, it } from 'vitest'
import { isValidKey, isWebUrl, keyFromLabel } from './lib'

describe('catalog helpers', () => {
  it('makes a key from a name, Vietnamese included', () => {
    expect(keyFromLabel('Team Plus')).toBe('team-plus')
    expect(keyFromLabel('Đã thanh toán!')).toBe('da-thanh-toan')
    expect(isValidKey(keyFromLabel('Đã thanh toán!'))).toBe(true)
  })

  it('checks keys like the backend does', () => {
    expect(isValidKey('team_plus-1')).toBe(true)
    expect(isValidKey('Team')).toBe(false)
    expect(isValidKey('')).toBe(false)
  })

  it('only takes web links', () => {
    expect(isWebUrl('')).toBe(true)
    expect(isWebUrl('https://x.io')).toBe(true)
    expect(isWebUrl('file:///c:/x')).toBe(false)
  })
})
