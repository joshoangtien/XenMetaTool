import { useEffect, useState } from 'react'
import { localeOf } from '@/i18n'

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['year', 31_536_000],
  ['month', 2_592_000],
  ['day', 86_400],
  ['hour', 3_600],
  ['minute', 60],
]

/** "1 phút trước", "5 giờ trước", "3 ngày trước"; `null` when under a minute (caller shows "Vừa xong"). */
export function relativeTime(iso: string, lng: string, now = Date.now()): string | null {
  const secs = Math.max(0, (now - new Date(iso).getTime()) / 1000)
  if (secs < 60) return null
  const [unit, size] = UNITS.find(([, s]) => secs >= s)!
  return new Intl.RelativeTimeFormat(localeOf(lng), { numeric: 'always' }).format(-Math.floor(secs / size), unit)
}

export const dateTime = (iso: string, lng: string) =>
  new Date(iso).toLocaleString(localeOf(lng), { dateStyle: 'medium', timeStyle: 'short' })

/** Re-render every `ms` so relative times stay fresh. */
export function useNow(ms = 30_000) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms)
    return () => clearInterval(id)
  }, [ms])
  return now
}
