import { describe, expect, it } from 'vitest'
import { actionLabel, exportFileName, fileFormatOf, hash, importWrites, pageNumbers, platformOf, sharedActions } from './lib'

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

describe('transfer helpers', () => {
  it('picks the format from the file name, CSV unless it says JSON', () => {
    expect(fileFormatOf('Accounts.JSON')).toBe('json')
    expect(fileFormatOf('accounts.csv')).toBe('csv')
    expect(fileFormatOf('accounts.txt')).toBe('csv')
  })

  it('marks files that hold secrets in their name', () => {
    const now = new Date('2026-10-31T12:00:00Z')
    expect(exportFileName('csv', false, now)).toBe('xenmeta-accounts-2026-10-31.csv')
    expect(exportFileName('json', true, now)).toBe('xenmeta-accounts-2026-10-31-SECRETS.json')
  })

  it('counts duplicates as writes only when updating', () => {
    expect(importWrites({ new: 3, duplicates: 2 }, 'skip')).toBe(3)
    expect(importWrites({ new: 3, duplicates: 2 }, 'update')).toBe(5)
  })
})

describe('sharedActions', () => {
  const check = { id: 'check', labels: { en: 'Check' } }
  const refresh = { id: 'refresh_token', labels: { en: 'Refresh' } }
  const platform = (key: string, actions: (typeof check)[]) => ({ key, label: key, color: '', url: '', billing_url: '', credentials: [], actions })
  const platforms = [platform('a', [check]), platform('b', [check, refresh]), platform('c', [])]

  it('merges the actions of the selected platforms, once each', () => {
    expect(sharedActions([{ platform: 'a' }, { platform: 'b' }], platforms)).toEqual([check, refresh])
  })

  it('offers nothing for platforms without actions, or none selected', () => {
    expect(sharedActions([{ platform: 'c' }], platforms)).toEqual([])
    expect(sharedActions([], platforms)).toEqual([])
  })
})

describe('hash', () => {
  it('is stable and non-negative', () => {
    expect(hash('a@example.com')).toBe(hash('a@example.com'))
    expect(hash('x'.repeat(500))).toBeGreaterThanOrEqual(0)
  })
})
