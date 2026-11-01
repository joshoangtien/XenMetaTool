import { KeyRound, RefreshCw, ShieldCheck, Zap, type LucideIcon } from 'lucide-react'
import { VALIDITIES, type Account, type AccountType, type FileFormat, type ImportPreview, type OnDuplicate, type Platform, type PlatformAction, type SortMode, type Validity } from './types'

const ACTION_ICONS: Record<string, LucideIcon> = { check: ShieldCheck, refresh_token: KeyRound, sync: RefreshCw }

/** Known actions get their own icon; anything a plugin adds gets a generic one. */
export const actionIcon = (id: string) => ACTION_ICONS[id] ?? Zap

/** 0-based page indexes to show, with null for "…": 1 … 4 5 6 … 28 */
export function pageNumbers(current: number, count: number): (number | null)[] {
  if (count <= 7) return Array.from({ length: count }, (_, i) => i)
  const pages = new Set([0, count - 1, current - 1, current, current + 1].filter((n) => n >= 0 && n < count))
  const sorted = [...pages].sort((a, b) => a - b)
  return sorted.flatMap((n, i) => (i > 0 && n - sorted[i - 1] > 1 ? [null, n] : [n]))
}

export const fileFormatOf = (name: string): FileFormat => (name.toLowerCase().endsWith('.json') ? 'json' : 'csv')

/** The name says when a file holds secrets, so it isn't shared by accident. */
export function exportFileName(format: FileFormat, withSecrets: boolean, now = new Date()) {
  const day = now.toLocaleDateString('sv') // YYYY-MM-DD, the user's own date
  return `xenmeta-accounts-${day}${withSecrets ? '-SECRETS' : ''}.${format === 'lines' ? 'txt' : format}`
}

/** Rows an import would write: duplicates only count when they get updated. */
export const importWrites = (p: Pick<ImportPreview, 'new' | 'duplicates'>, onDuplicate: OnDuplicate) => p.new + (onDuplicate === 'update' ? p.duplicates : 0)

export const LINE_COLUMNS = ['email', 'password', 'totp_secret', 'recovery_email', 'cookie', 'access_token', 'refresh_token', 'session_token', 'api_key', 'plan', 'category', 'tags', 'note', 'ignore'] as const

/** The usual `email|pass|2FA|recovery`, then cells the user hasn't said anything about. */
export const defaultColumns = (count: number): string[] =>
  Array.from({ length: count }, (_, i) => ['email', 'password', 'totp_secret', 'recovery_email'][i] ?? 'ignore')

/** Cells in the longest of the first lines: enough to offer a picker for each without scanning a huge paste. */
export const lineCellCount = (text: string, separator: string) =>
  separator ? Math.max(0, ...text.split('\n', 50).map((line) => (line.trim() ? line.split(separator).length : 0))) : 0

/** `a; b, c` → tags, in order, without blanks or repeats. */
export const parseTags = (text: string) => [...new Set(text.split(/[;,]/).map((t) => t.trim()).filter(Boolean))]

export const allTags = (accounts: Pick<Account, 'tags'>[]) => [...new Set(accounts.flatMap((a) => a.tags))].sort((a, b) => a.localeCompare(b))

/** Counts for the overview; `unchecked` is a separate question from status. */
export function summarize(accounts: Pick<Account, 'validity' | 'checked_at'>[]) {
  const byValidity = Object.fromEntries(VALIDITIES.map((v) => [v, 0])) as Record<Validity, number>
  for (const a of accounts) byValidity[a.validity]++
  return { total: accounts.length, unchecked: accounts.filter((a) => !a.checked_at).length, ...byValidity }
}

export type AccountFilter = { query: string; validity: Validity | 'all'; tag: string; category: string }

export function filterAccounts<T extends Pick<Account, 'email' | 'note' | 'tags' | 'validity' | 'category_id'>>(accounts: T[], { query, validity, tag, category }: AccountFilter) {
  const q = query.trim().toLowerCase()
  return accounts.filter(
    (a) =>
      (validity === 'all' || a.validity === validity) &&
      (!tag || a.tags.includes(tag)) &&
      (!category || a.category_id === category) &&
      (!q || a.email.toLowerCase().includes(q) || a.note.toLowerCase().includes(q) || a.tags.some((t) => t.toLowerCase().includes(q))),
  )
}

/** `stalest`: what to look at next — never checked first, then the longest ago. Otherwise the server's order. */
export function sortAccounts<T extends Pick<Account, 'checked_at'>>(accounts: T[], mode: SortMode) {
  if (mode !== 'stalest') return accounts
  const at = (a: T) => (a.checked_at ? new Date(a.checked_at).getTime() : 0)
  return [...accounts].sort((a, b) => at(a) - at(b))
}

/** An account can hold a type an admin has since renamed or removed: show the raw key rather than nothing. */
export const typeOf = (types: AccountType[], key: string): AccountType => types.find((t) => t.key === key) ?? { key, label: key, color: '#71717a' }

/** An account can outlive its plugin (removed from the backend): still show it, with no links or actions. */
export const platformOf = (list: Platform[], key: string): Platform =>
  list.find((p) => p.key === key) ?? { key, label: key, color: '#71717a', url: '', billing_url: '', credentials: [], actions: [] }

/** Actions at least one of these accounts' platforms offers, for the bulk bar. The backend leaves out the others. */
export function sharedActions(accounts: Pick<Account, 'platform'>[], platforms: Platform[]): PlatformAction[] {
  const keys = new Set(accounts.map((a) => a.platform))
  const byId = new Map<string, PlatformAction>()
  for (const p of platforms) {
    if (!keys.has(p.key)) continue
    for (const action of p.actions) if (!byId.has(action.id)) byId.set(action.id, action)
  }
  return [...byId.values()]
}

/** Action labels come from the plugin, per locale ("vi", or "vi-VN" from the browser). */
export function actionLabel(action: PlatformAction, language: string) {
  const { labels } = action
  return labels[language] ?? labels[language.split('-')[0]] ?? labels.en ?? action.id
}

/** Stable small hash for picking an avatar gradient. */
export function hash(s: string) {
  let h = 0
  for (const c of s) h = (h * 31 + c.charCodeAt(0)) | 0
  return Math.abs(h)
}
