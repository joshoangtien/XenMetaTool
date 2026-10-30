import { afterEach, describe, expect, it, vi } from 'vitest'
import { getAccessToken } from '@/core/api'
import { session } from './session'

const me = { id: 'u1', email: 'a@example.com', name: '', email_verified: true, roles: ['user'], permissions: ['tasks.read'], plan: { id: 'free', expires_at: null, features: [], limits: {} }, created_at: '' }
const ok = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })

afterEach(() => vi.unstubAllGlobals())

describe('session', () => {
  it('login stores the access token in memory and exposes the user', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ok({ access_token: 'acc', expires_in: 900, session_id: 's1', user: me })))
    await session.login('a@example.com', 'pw', true)
    expect(session.get()).toMatchObject({ status: 'authenticated', sessionId: 's1' })
    expect(getAccessToken()).toBe('acc')
    expect(localStorage.length + sessionStorage.length).toBe(0) // nothing persisted
  })

  it('concurrent refreshes share one request', async () => {
    const fetch = vi.fn(async () => ok({ access_token: 'acc2', expires_in: 900, session_id: 's1', user: me }))
    vi.stubGlobal('fetch', fetch)
    await Promise.all([session.refresh(), session.refresh(), session.refresh()])
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('logout clears everything even if the server call fails', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('offline') }))
    await session.logout()
    expect(session.get().status).toBe('anonymous')
    expect(getAccessToken()).toBe('')
  })
})
