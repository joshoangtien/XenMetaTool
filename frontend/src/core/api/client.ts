import { getBaseUrl, getToken, initAuth } from './auth'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : `HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

type Unauthorized = () => void
const unauthorized = new Set<Unauthorized>()

/** Subscribe to 401s — the app shell shows the token dialog. */
export function onUnauthorized(cb: Unauthorized) {
  unauthorized.add(cb)
  return () => void unauthorized.delete(cb)
}

export type RequestOptions = Omit<RequestInit, 'body'> & { json?: unknown; timeoutMs?: number }

/** Low-level fetch against `/api` with auth + timeout. Returns the raw Response (used for streams). */
export async function apiFetch(path: string, { json, timeoutMs, headers, signal, ...init }: RequestOptions = {}) {
  await initAuth()
  const h = new Headers(headers)
  const token = getToken()
  if (token) h.set('Authorization', `Bearer ${token}`)
  if (json !== undefined) h.set('Content-Type', 'application/json')

  const signals = [signal, timeoutMs ? AbortSignal.timeout(timeoutMs) : undefined].filter((s): s is AbortSignal => !!s)
  const res = await fetch(`${getBaseUrl()}/api${path}`, {
    ...init,
    headers: h,
    body: json !== undefined ? JSON.stringify(json) : undefined,
    signal: signals.length ? AbortSignal.any(signals) : undefined,
    credentials: 'omit', // bearer token only — no cookies, so no CSRF surface
  })
  if (res.status === 401) unauthorized.forEach((cb) => cb())
  return res
}

/** JSON request. Throws `ApiError` with the server's `detail` on non-2xx. */
export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const res = await apiFetch(path, { timeoutMs: 15_000, ...options })
  if (!res.ok) {
    let detail: unknown = res.statusText
    try {
      detail = ((await res.json()) as { detail?: unknown }).detail ?? detail
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

export const errorMessage = (e: unknown) =>
  e instanceof ApiError ? (typeof e.detail === 'string' ? e.detail : e.message) : e instanceof Error ? e.message : String(e)
