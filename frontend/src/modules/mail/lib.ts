import { toast } from 'sonner'
import { copyText } from '@/core/platform'
import type { MailFilter, MailMessage } from './types'

/** "520:47" — minutes:seconds since `iso`. */
export function elapsed(iso: string, now: number): string {
  const secs = Math.max(0, Math.floor((now - new Date(iso).getTime()) / 1000))
  return `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, '0')}`
}

/** `Name <a@b.c>` → name + address; a bare address is its own name. */
export function parseSender(raw: string): { name: string; email: string } {
  const m = raw.match(/^\s*"?([^"<]*?)"?\s*<([^>]+)>\s*$/)
  return m ? { name: m[1].trim() || m[2], email: m[2] } : { name: raw.trim(), email: '' }
}

export const matchesFilter =(m: MailMessage, f: MailFilter) =>
  f === 'all' || (f === 'unread' ? !m.read : f === 'starred' ? m.starred : m.is_verification)

export function filterMessages(list: MailMessage[], f: MailFilter, q: string) {
  const needle = q.trim().toLowerCase()
  return list.filter(
    (m) => matchesFilter(m, f) && (!needle || m.subject.toLowerCase().includes(needle) || m.sender.toLowerCase().includes(needle)),
  )
}

export const filterCounts = (list: MailMessage[]) =>
  Object.fromEntries((['all', 'unread', 'starred', 'verification'] as const).map((f) => [f, list.filter((m) => matchesFilter(m, f)).length])) as Record<
    MailFilter,
    number
  >

/**
 * The iframe document for an e-mail. The frame is sandboxed without scripts or same-origin, and this
 * CSP blocks everything remote (tracking pixels, CSS beacons). Links open in a new tab.
 */
export function emailDocument(body: string): string {
  // a <meta refresh> could still navigate the frame; <base> could redirect links — drop both
  const safe = /<[a-z!/][^>]*>/i.test(body)
    ? body.replace(/<meta\b[^>]*>/gi, '').replace(/<base\b[^>]*>/gi, '')
    : `<pre>${body.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')}</pre>` // plain text mail
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data: cid:; style-src 'unsafe-inline'; font-src data:">
<base target="_blank">
<style>body{margin:0;padding:16px;font:14px/1.55 system-ui,-apple-system,Segoe UI,sans-serif;color:#18181b;background:#fff;word-break:break-word}img{max-width:100%;height:auto}table{max-width:100%}pre{margin:0;font:inherit;white-space:pre-wrap}</style>
</head><body>${safe}</body></html>`
}

/** True when the key looks like a keyboard shortcut target (not typing in a field or using a dialog). */
export function isShortcut(e: KeyboardEvent, key: string) {
  const el = e.target as HTMLElement | null
  if (e.metaKey || e.ctrlKey || e.altKey || e.key.toLowerCase() !== key) return false
  if (el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))) return false
  return !document.querySelector('[role="dialog"][data-state="open"]') // closing dialogs linger during their animation
}

export async function copyWithToast(text: string, msg: string) {
  await copyText(text)
  toast.success(msg)
}
