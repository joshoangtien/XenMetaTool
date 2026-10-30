import { api, refreshTransport, setAccessToken, setRefreshHandler } from '@/core/api'
import type { Me, SessionResponse } from './types'

export type SessionState =
  | { status: 'loading'; user: null; sessionId: null }
  | { status: 'anonymous'; user: null; sessionId: null }
  | { status: 'authenticated'; user: Me; sessionId: string }

let state: SessionState = { status: 'loading', user: null, sessionId: null }
let refreshToken = '' // desktop release only (memory); browsers use the httpOnly cookie
let timer: ReturnType<typeof setTimeout> | undefined
let inflight: Promise<boolean> | null = null
const listeners = new Set<() => void>()

function set(next: SessionState) {
  state = next
  listeners.forEach((l) => l())
}

function apply(res: SessionResponse) {
  setAccessToken(res.access_token)
  if (res.refresh_token) refreshToken = res.refresh_token
  set({ status: 'authenticated', user: res.user, sessionId: res.session_id })
  // refresh proactively at ~80% of the access token's life so requests rarely hit a 401
  clearTimeout(timer)
  timer = setTimeout(() => void session.refresh(), Math.max(10, res.expires_in * 0.8) * 1000)
}

function clear() {
  clearTimeout(timer)
  refreshToken = ''
  setAccessToken('')
  set({ status: 'anonymous', user: null, sessionId: null })
}

const refreshBody = () => (refreshTransport === 'body' && refreshToken ? { refresh_token: refreshToken } : undefined)

export const session = {
  get: () => state,
  subscribe(cb: () => void) {
    listeners.add(cb)
    return () => void listeners.delete(cb)
  },

  /** On startup: resume a session from the refresh cookie, if any. */
  async bootstrap() {
    if (!(await session.refresh())) clear()
  },

  async login(email: string, password: string, remember: boolean) {
    apply(await api<SessionResponse>('/auth/login', { method: 'POST', json: { email, password, remember, transport: refreshTransport } }))
  },

  /** Single-flight: concurrent 401s share one refresh request. */
  refresh(): Promise<boolean> {
    inflight ??= api<SessionResponse>('/auth/refresh', { method: 'POST', json: refreshBody() })
      .then((res) => {
        apply(res)
        return true
      })
      .catch(() => {
        if (state.status !== 'loading') clear()
        return false
      })
      .finally(() => {
        inflight = null
      })
    return inflight
  },

  async logout() {
    try {
      await api('/auth/logout', { method: 'POST', json: refreshBody() ?? {} })
    } catch {
      /* already gone server-side — clear locally anyway */
    }
    clear()
  },

  /** Signed out elsewhere (revoked session, disabled account). */
  expire: clear,

  /** Re-read the profile after roles/plan changed. */
  async reloadUser() {
    if (state.status !== 'authenticated') return
    const user = await api<Me>('/auth/me')
    set({ ...state, user })
  },
}

setRefreshHandler(() => session.refresh())
