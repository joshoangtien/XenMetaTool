import { describe, expect, it } from 'vitest'
import { actionLabel, allTags, defaultColumns, exportFileName, fileFormatOf, filterAccounts, hash, importWrites, lineCellCount, pageNumbers, parseTags, platformOf, sharedActions, sortAccounts, summarize, typeOf } from './lib'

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
    expect(exportFileName('lines', true, now)).toBe('xenmeta-accounts-2026-10-31-SECRETS.txt')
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

describe('tracking helpers', () => {
  const a = { email: 'a@x.io', note: 'from Linh', tags: ['b1', 'vip'], validity: 'valid' as const, checked_at: '2026-10-02T00:00:00Z', category_id: 'c1' }
  const b = { email: 'b@x.io', note: '', tags: ['b1'], validity: 'banned' as const, checked_at: '2026-10-01T00:00:00Z', category_id: null }
  const c = { email: 'c@x.io', note: '', tags: [], validity: 'unknown' as const, checked_at: null, category_id: null }
  const all = [a, b, c]
  const none = { query: '', validity: 'all', tag: '', category: '' } as const

  it('counts each status, and what was never checked', () => {
    expect(summarize(all)).toMatchObject({ total: 3, valid: 1, banned: 1, unknown: 1, expired: 0, unchecked: 1 })
  })

  it('filters by status, tag, and text in the email, note or tags', () => {
    expect(filterAccounts(all, { ...none, validity: 'banned' })).toEqual([b])
    expect(filterAccounts(all, { ...none, tag: 'vip' })).toEqual([a])
    expect(filterAccounts(all, { ...none, query: 'LINH' })).toEqual([a])
    expect(filterAccounts(all, { ...none, query: 'b1' })).toEqual([a, b])
    expect(filterAccounts(all, { ...none, category: 'c1' })).toEqual([a])
    expect(filterAccounts(all, none)).toEqual(all)
  })

  it('puts the never checked first, then the longest ago', () => {
    expect(sortAccounts(all, 'stalest')).toEqual([c, b, a])
    expect(sortAccounts(all, 'recent')).toBe(all)
  })

  it('shows the raw key for a type that is gone', () => {
    expect(typeOf([{ key: 'free', label: 'FREE', color: '#000' }], 'free').label).toBe('FREE')
    expect(typeOf([], 'team').label).toBe('team')
  })

  it('lists tags once, sorted', () => {
    expect(allTags(all)).toEqual(['b1', 'vip'])
  })

  it('parses tags people type', () => {
    expect(parseTags(' a; b, a ;; ')).toEqual(['a', 'b'])
  })

  it('reads the shape of pasted lines', () => {
    expect(lineCellCount('a|b|c\n\na|b|c|d\n', '|')).toBe(4)
    expect(lineCellCount('', '|')).toBe(0)
    expect(lineCellCount('a|b', '')).toBe(0)
    expect(defaultColumns(5)).toEqual(['email', 'password', 'totp_secret', 'recovery_email', 'ignore'])
  })
})

describe('hash', () => {
  it('is stable and non-negative', () => {
    expect(hash('a@example.com')).toBe(hash('a@example.com'))
    expect(hash('x'.repeat(500))).toBeGreaterThanOrEqual(0)
  })
})
