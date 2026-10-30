import { describe, expect, it, vi } from 'vitest'
import { RealtimeClient, type RealtimeEvent } from './client'

const ev = (topic: string): RealtimeEvent => ({ id: topic, topic, data: null, ts: 0, origin: 'x' })

describe('RealtimeClient.emit', () => {
  it('routes by topic prefix and supports unsubscribe', () => {
    const c = new RealtimeClient()
    const tasks = vi.fn()
    const all = vi.fn()
    const off = c.subscribe('task.', tasks)
    c.subscribe('', all)

    c.emit(ev('task.updated'))
    c.emit(ev('accounts.changed'))
    expect(tasks).toHaveBeenCalledTimes(1)
    expect(all).toHaveBeenCalledTimes(2)

    off()
    c.emit(ev('task.log'))
    expect(tasks).toHaveBeenCalledTimes(1)
  })

  it('isolates a failing handler from the others', () => {
    const c = new RealtimeClient()
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const ok = vi.fn()
    c.subscribe('x', () => {
      throw new Error('boom')
    })
    c.subscribe('x', ok)
    c.emit(ev('x'))
    expect(ok).toHaveBeenCalled()
  })
})
