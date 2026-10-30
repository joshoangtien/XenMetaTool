import { invoke } from '@tauri-apps/api/core'
import { writeText } from '@tauri-apps/plugin-clipboard-manager'
import { openUrl } from '@tauri-apps/plugin-opener'

/** Desktop (Tauri webview) vs plain browser. */
export const isTauri = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window

export type BackendConfig = { url: string; token: string }

/** Tauri: the shell starts the backend with a fresh random token per launch and hands it over here. */
export async function getBackendConfig(): Promise<BackendConfig | null> {
  if (!isTauri) return null
  try {
    return await invoke<BackendConfig>('backend_config')
  } catch {
    return null
  }
}

const SAFE_PROTOCOLS = new Set(['http:', 'https:'])

/** Open a URL in the system browser (Tauri) or a new tab. Only http(s) — never javascript:, file:, etc. */
export function openExternal(url: string) {
  let parsed: URL
  try {
    parsed = new URL(url)
  } catch {
    return
  }
  if (!SAFE_PROTOCOLS.has(parsed.protocol)) return
  if (isTauri) return openUrl(parsed.href)
  window.open(parsed.href, '_blank', 'noopener,noreferrer')
}

/** Desktop only: Chrome with a profile folder of its own for this account. */
export const openAccountProfile = (accountId: string, url: string) => invoke<void>('open_account_profile', { accountId, url })

export const deleteAccountProfiles = (accountIds: string[]) => invoke<void>('delete_account_profiles', { accountIds })

/** Hand a generated file to the user: the browser's (or webview's) download. */
export function saveFile(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000) // the download has to start first
}

/** Native clipboard in Tauri; in a browser, the Clipboard API with an execCommand fallback
 *  (the API is often denied in embedded webviews or once the click's user activation expires). */
export async function copyText(text: string) {
  if (isTauri) return writeText(text)
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const el = document.createElement('textarea')
    el.value = text
    el.setAttribute('readonly', '')
    el.style.cssText = 'position:fixed;opacity:0;pointer-events:none'
    document.body.appendChild(el)
    el.select()
    const ok = document.execCommand('copy')
    el.remove()
    if (!ok) throw new Error('Clipboard unavailable')
  }
}
