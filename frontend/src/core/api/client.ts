import { getAccessToken, getBaseUrl, initAuth, tryRefresh } from './auth'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown
  /** stable machine-readable reason from the backend (e.g. `invalid_credentials`) */
  readonly code: string

  constructor(status: number, detail: unknown, code = '') {
    super(typeof detail === 'string' ? detail : `HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.code = code
  }
}

/** `json` (serialised, Content-Type set) or a raw `body` (FormData upload: the browser sets the multipart boundary). */
export type RequestOptions = Omit<RequestInit, 'body'> & { json?: unknown; body?: BodyInit; timeoutMs?: number; retryAuth?: boolean }

/** Endpoints that work without a session (no bearer, no refresh-and-retry). */
const PUBLIC_AUTH = new Set([
  '/auth/config',
  '/auth/register',
  '/auth/login',
  '/auth/refresh',
  '/auth/logout',
  '/auth/password/forgot',
  '/auth/password/reset',
  '/auth/email/verify',
])
const isAuthPath = (path: string) => {
  const p = path.split('?')[0]
  return PUBLIC_AUTH.has(p) || p.startsWith('/mail/shared') // guest inbox: share key, no session
}

/** Low-level fetch against `/api` with auth + timeout. On a 401 it refreshes the session once and retries. */
export async function apiFetch(path: string, options: RequestOptions = {}): Promise<Response> {
  const { json, body, timeoutMs, headers, signal, retryAuth = true, ...init } = options
  await initAuth()
  const h = new Headers(headers)
  const token = getAccessToken()
  if (token && !isAuthPath(path)) h.set('Authorization', `Bearer ${token}`)
  if (json !== undefined) h.set('Content-Type', 'application/json')
  // marks our own requests: the backend requires it before trusting the refresh cookie (CSRF guard)
  h.set('X-XM-Client', 'web')

  const signals = [signal, timeoutMs ? AbortSignal.timeout(timeoutMs) : undefined].filter((s): s is AbortSignal => !!s)
  const res = await fetch(`${getBaseUrl()}/api${path}`, {
    ...init,
    headers: h,
    body: json !== undefined ? JSON.stringify(json) : body,
    signal: signals.length ? AbortSignal.any(signals) : undefined,
    // only the auth endpoints need the refresh cookie; everything else is bearer-only
    credentials: path.startsWith('/auth/') ? 'include' : 'omit',
  })
  if (res.status === 401 && retryAuth && !isAuthPath(path) && (await tryRefresh())) {
    return apiFetch(path, { ...options, retryAuth: false })
  }
  return res
}

/** JSON request. Throws `ApiError` with the server's `detail` / `code` on non-2xx. */
export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const res = await apiFetch(path, { timeoutMs: 15_000, ...options })
  if (!res.ok) {
    let detail: unknown = res.statusText
    let code = ''
    try {
      const body = (await res.json()) as { detail?: unknown; code?: string }
      detail = body.detail ?? detail
      code = body.code ?? ''
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail, code)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

export const errorMessage = (e: unknown) =>
  e instanceof ApiError ? (typeof e.detail === 'string' ? e.detail : e.message) : e instanceof Error ? e.message : String(e)
