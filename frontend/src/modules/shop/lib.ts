import type { KeyboardEvent } from 'react'
/** Định dạng & bảng tra dùng chung cho các màn hình shop. */

const vnd = new Intl.NumberFormat('vi-VN')

export const money = (n: number | null | undefined) => `${vnd.format(Math.round(n ?? 0))}đ`
export const num = (n: number | null | undefined) => vnd.format(n ?? 0)

/** 1.250.000đ -> 1,25tr ; 35.000đ -> 35k */
export function compactMoney(n: number): string {
  const a = Math.abs(n)
  if (a >= 1_000_000_000) return `${+(n / 1_000_000_000).toFixed(2)}tỷ`
  if (a >= 1_000_000) return `${+(n / 1_000_000).toFixed(2)}tr`
  if (a >= 1_000) return `${+(n / 1_000).toFixed(1)}k`
  return String(n)
}

export function fileSize(bytes: number | null | undefined): string {
  if (!bytes) return '0 B'
  const u = ['B', 'KB', 'MB', 'GB']
  const i = Math.min(u.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)))
  return `${(bytes / 1024 ** i).toFixed(i ? 1 : 0)} ${u[i]}`
}

/** 'YYYY-MM-DD' theo giờ máy */
export const isoDate = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

/** "15/11" từ 'YYYY-MM-DD' */
export const dayLabel = (iso: string) => {
  const [, m, d] = iso.slice(0, 10).split('-')
  return `${d}/${m}`
}

export type Tone = 'success' | 'warning' | 'destructive' | 'info' | 'muted' | 'primary'
export const TONE: Record<Tone, string> = {
  success: 'border-success/25 bg-success/10 text-success',
  warning: 'border-warning/25 bg-warning/10 text-warning',
  destructive: 'border-destructive/25 bg-destructive/10 text-destructive',
  info: 'border-info/25 bg-info/10 text-info',
  primary: 'border-primary/25 bg-primary/10 text-primary',
  muted: 'border-border bg-muted text-muted-foreground',
}

export const ORDER_TONE: Record<string, Tone> = {
  awaiting_payment: 'info',
  pending: 'warning',
  completed: 'success',
  cancelled: 'destructive',
  expired: 'muted',
}
export const PAYMENT_TONE: Record<string, Tone> = { pending: 'warning', success: 'success', failed: 'destructive' }
export const CLAIM_TONE: Record<string, Tone> = { open: 'warning', replaced: 'success', refunded: 'success', rejected: 'destructive' }
export const EVENT_TONE: Record<string, Tone> = { live: 'success', scheduled: 'info', ended: 'muted', off: 'muted' }

/** Icon nút Telegram: emoji hiện thẳng, ID custom emoji (chuỗi số) hiện dạng nhãn */
export const isCustomEmoji = (v: string | null | undefined) => /^\d{5,32}$/.test(v ?? '')

/** Hàng bảng bấm được (mở chi tiết), dùng được bằng bàn phím. */
export const rowProps = (onOpen: () => void) => ({
  tabIndex: 0,
  className: 'cursor-pointer',
  onClick: onOpen,
  onKeyDown: (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onOpen()
    }
  },
})

/** ISO -> giá trị cho <input type="datetime-local"> (giờ máy) */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
/** <input type="datetime-local"> -> ISO (UTC) */
export const fromLocalInput = (v: string) => (v ? new Date(v).toISOString() : null)
