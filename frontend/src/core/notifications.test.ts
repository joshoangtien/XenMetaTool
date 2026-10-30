import { beforeEach, describe, expect, it } from 'vitest'
import { notifications } from './notifications'

beforeEach(() => notifications.clear())

describe('notifications store', () => {
  it('keeps newest first, dedupes by id, caps at 50', () => {
    notifications.push({ id: 'a', level: 'info', title: 'A' })
    notifications.push({ id: 'a', level: 'info', title: 'A again' })
    notifications.push({ level: 'error', title: 'B' })
    expect(notifications.get().map((n) => n.title)).toEqual(['B', 'A'])
    for (let i = 0; i < 60; i++) notifications.push({ level: 'info', title: String(i) })
    expect(notifications.get()).toHaveLength(50)
  })

  it('marks all read', () => {
    notifications.push({ level: 'info', title: 'A' })
    notifications.markAllRead()
    expect(notifications.get().every((n) => n.read)).toBe(true)
  })
})
