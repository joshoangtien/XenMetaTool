import { afterEach, describe, expect, it, vi } from 'vitest'
import { waitForBackend } from './health'

afterEach(() => vi.unstubAllGlobals())

describe('waitForBackend', () => {
  it('keeps polling through connection errors and 502s until the backend answers', async () => {
    const fetch = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(new Response('', { status: 502 }))
      .mockResolvedValueOnce(new Response('{"status":"ok"}', { status: 200 }))
    vi.stubGlobal('fetch', fetch)
    await expect(waitForBackend({ timeoutMs: 5_000 })).resolves.toBe(true)
    expect(fetch).toHaveBeenCalledTimes(3)
  })

  it('gives up after the timeout', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(waitForBackend({ timeoutMs: 300 })).resolves.toBe(false)
  })
})
