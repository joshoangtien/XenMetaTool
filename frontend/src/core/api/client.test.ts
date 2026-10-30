import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, errorMessage } from './client'
import { setAccessToken, setRefreshHandler } from './auth'

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

function mockFetch(...responses: Response[]) {
  const fn = vi.fn(async () => responses.shift() ?? json(500, {}))
  vi.stubGlobal('fetch', fn)
  return fn
}
const call = (fetch: ReturnType<typeof mockFetch>, i = 0) => fetch.mock.calls[i] as unknown as [string, RequestInit]

afterEach(() => {
  vi.unstubAllGlobals()
  setAccessToken('')
  setRefreshHandler(null)
})

describe('api()', () => {
  it('sends JSON and the bearer token, no cookies outside /auth', async () => {
    const fetch = mockFetch(json(200, { ok: true }))
    setAccessToken('access-1')
    await expect(api('/x', { method: 'POST', json: { a: 1 } })).resolves.toEqual({ ok: true })
    const [url, init] = call(fetch)
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/x')
    expect(headers.get('Authorization')).toBe('Bearer access-1')
    expect(headers.get('X-XM-Client')).toBe('web')
    expect(init.body).toBe('{"a":1}')
    expect(init.credentials).toBe('omit')
  })

  it('public auth endpoints get the refresh cookie but never the bearer', async () => {
    const fetch = mockFetch(json(200, {}))
    setAccessToken('access-1')
    await api('/auth/refresh', { method: 'POST' })
    const [, init] = call(fetch)
    expect(new Headers(init.headers).has('Authorization')).toBe(false)
    expect(init.credentials).toBe('include')
  })

  it('refreshes once on 401 and retries with the new token', async () => {
    const fetch = mockFetch(json(401, { detail: 'expired' }), json(200, { ok: 1 }))
    setAccessToken('old')
    setRefreshHandler(async () => {
      setAccessToken('new')
      return true
    })
    await expect(api('/x')).resolves.toEqual({ ok: 1 })
    expect(new Headers(call(fetch, 1)[1].headers).get('Authorization')).toBe('Bearer new')
  })

  it('gives up when refresh fails', async () => {
    mockFetch(json(401, { detail: 'Not authenticated' }))
    setRefreshHandler(async () => false)
    const err = await api('/x').catch((e: unknown) => e)
    expect((err as ApiError).status).toBe(401)
  })

  it('throws ApiError carrying detail and code', async () => {
    mockFetch(json(400, { detail: 'This key is invalid', code: 'invalid_key' }))
    const err = await api('/x').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).code).toBe('invalid_key')
    expect(errorMessage(err)).toBe('This key is invalid')
  })
})
