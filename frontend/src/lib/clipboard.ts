import { writeText } from '@tauri-apps/plugin-clipboard-manager'

const isTauri = '__TAURI_INTERNALS__' in window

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
