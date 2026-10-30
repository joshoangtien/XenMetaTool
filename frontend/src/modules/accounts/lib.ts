import { KeyRound, RefreshCw, ShieldCheck, Zap, type LucideIcon } from 'lucide-react'
import type { Account, FileFormat, ImportPreview, OnDuplicate, Platform, PlatformAction } from './types'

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
  return `xenmeta-accounts-${day}${withSecrets ? '-SECRETS' : ''}.${format}`
}

/** Rows an import would write: duplicates only count when they get updated. */
export const importWrites = (p: Pick<ImportPreview, 'new' | 'duplicates'>, onDuplicate: OnDuplicate) => p.new + (onDuplicate === 'update' ? p.duplicates : 0)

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
