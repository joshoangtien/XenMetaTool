import { env } from '@/core/env'
import { getBackendConfig, isTauri } from '@/core/platform'

/**
 * Where the API lives and the current access token.
 *  - The access token is kept in memory only (never storage) and is short-lived (15 min).
 *  - Browser: the refresh token is an httpOnly cookie the page can't read.
 *  - Desktop release: the webview is cross-origin to the backend, so cookies don't apply; the refresh
 *    token stays in memory too (sign in again after restarting the app).
 */
let baseUrl = env.apiUrl
let accessToken = ''
let ready: Promise<void> | null = null
let refreshHandler: (() => Promise<boolean>) | null = null
const listeners = new Set<() => void>()

/** Tokens travel in JSON on the desktop release, as an httpOnly cookie everywhere else. */
export const refreshTransport: 'cookie' | 'body' = isTauri && !env.isDev ? 'body' : 'cookie'

export function initAuth(): Promise<void> {
  ready ??= getBackendConfig().then((cfg) => {
    // dev: the page comes from Vite, which proxies /api — keep same-origin
    if (cfg && !env.isDev) baseUrl = cfg.url
  })
  return ready
}

export const getBaseUrl = () => baseUrl
export const getAccessToken = () => accessToken

export function setAccessToken(value: string) {
  if (value === accessToken) return
  accessToken = value
  listeners.forEach((l) => l())
}

/** Fires when the access token changes (sign-in, refresh, sign-out) so streams can reconnect. */
export function onTokenChange(cb: () => void) {
  listeners.add(cb)
  return () => void listeners.delete(cb)
}

/** The session layer registers how to refresh; the HTTP client calls it on a 401. */
export function setRefreshHandler(fn: (() => Promise<boolean>) | null) {
  refreshHandler = fn
}

export const tryRefresh = () => (refreshHandler ? refreshHandler() : Promise.resolve(false))
