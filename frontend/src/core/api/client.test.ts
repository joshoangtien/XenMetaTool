import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, errorMessage, onUnauthorized } from './client'
import { setToken } from './auth'

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))
  vi.stubGlobal('fetch', fn)
  return fn
}

afterEach(() => {
  vi.unstubAllGlobals()
  setToken('')
})

describe('api()', () => {
  it('sends JSON and the bearer token, never cookies', async () => {
    const fetch = mockFetch(200, { ok: true })
    setToken('secret-token')
    await expect(api('/x', { method: 'POST', json: { a: 1 } })).resolves.toEqual({ ok: true })

    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/x')
    expect(headers.get('Authorization')).toBe('Bearer secret-token')
    expect(headers.get('Content-Type')).toBe('application/json')
    expect(init.body).toBe('{"a":1}')
    expect(init.credentials).toBe('omit')
  })

  it('omits Authorization when no token is set', async () => {
    const fetch = mockFetch(200, {})
    await api('/x')
    const [, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
    expect(new Headers(init.headers).has('Authorization')).toBe(false)
  })

  it('throws ApiError carrying the server detail', async () => {
    mockFetch(404, { detail: 'Account not found' })
    const err = await api('/x').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(404)
    expect(errorMessage(err)).toBe('Account not found')
  })

  it('notifies unauthorized listeners on 401', async () => {
    mockFetch(401, { detail: 'Unauthorized' })
    const cb = vi.fn()
    const off = onUnauthorized(cb)
    await api('/x').catch(() => {})
    off()
    expect(cb).toHaveBeenCalledOnce()
  })
})
