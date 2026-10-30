import { env } from '@/core/env'
import { getBackendConfig } from '@/core/platform'

/**
 * Where the API lives and which bearer token to send.
 *  - Tauri:   both come from the shell (`backend_config` command), token rotates every launch.
 *  - Browser: same-origin by default; token entered by the user, kept in sessionStorage
 *             (cleared when the tab closes — never localStorage).
 */
const STORAGE_KEY = 'xenmeta.token'

let baseUrl = env.apiUrl
let token = readStored() || env.devToken
let ready: Promise<void> | null = null
const listeners = new Set<() => void>()

function readStored() {
  try {
    return sessionStorage.getItem(STORAGE_KEY) ?? ''
  } catch {
    return ''
  }
}

export function initAuth(): Promise<void> {
  ready ??= getBackendConfig().then((cfg) => {
    if (!cfg) return
    // dev: the page comes from Vite, which proxies /api — keep same-origin
    if (!env.isDev) baseUrl = cfg.url
    token = cfg.token
  })
  return ready
}

export const getBaseUrl = () => baseUrl
export const getToken = () => token

export function setToken(value: string) {
  token = value.trim()
  try {
    if (token) sessionStorage.setItem(STORAGE_KEY, token)
    else sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    /* storage unavailable — keep in memory */
  }
  listeners.forEach((l) => l())
}

/** Fires when the token changes (e.g. user entered a new one) so streams can reconnect. */
export function onTokenChange(cb: () => void) {
  listeners.add(cb)
  return () => void listeners.delete(cb)
}
