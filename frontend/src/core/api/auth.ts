import { env } from '@/core/env'
import { getBackendConfig, isTauri } from '@/core/platform'

/**
 * Where the API lives and the current access token.
 *  - The access token is kept in memory only (never storage) and is short-lived (15 min).
 *  - Browser, and the desktop app (its window loads the server's own pages): the refresh token is an
 *    httpOnly cookie on the server's origin that the page can't read.
 *  - A desktop build serving the UI from the app bundle (tauri:// — cross-origin to the API, cookies
 *    don't apply): the refresh token stays in memory (sign in again after restarting the app).
 */
let baseUrl = env.apiUrl
let accessToken = ''
let ready: Promise<void> | null = null
let refreshHandler: (() => Promise<boolean>) | null = null
const listeners = new Set<() => void>()

/** UI served from the desktop bundle rather than from the server. */
const bundledPage =
  typeof location !== 'undefined' && (location.protocol === 'tauri:' || location.hostname === 'tauri.localhost')

/** Tokens travel in JSON only for a bundled desktop UI, as an httpOnly cookie everywhere else. */
export const refreshTransport: 'cookie' | 'body' = isTauri && !env.isDev && bundledPage ? 'body' : 'cookie'

export function initAuth(): Promise<void> {
  ready ??= getBackendConfig().then((cfg) => {
    // dev: the page comes from Vite, which proxies /api; desktop on the server's pages: same-origin
    if (cfg && !env.isDev && bundledPage) baseUrl = cfg.url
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
