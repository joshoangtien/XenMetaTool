import { ApiError } from '@/core/api'
import i18n from './index'

/** Localized message for an API error: backend `code` → `errors.<code>`, then HTTP status, then the raw detail. */
export function describeError(e: unknown): string {
  if (e instanceof ApiError) {
    const byCode = e.code && `errors.codes.${e.code}`
    if (byCode && i18n.exists(byCode)) return i18n.t(byCode as never)
    const byStatus = `errors.status.${e.status}`
    if (i18n.exists(byStatus)) return i18n.t(byStatus as never)
    return typeof e.detail === 'string' ? e.detail : e.message
  }
  return e instanceof Error ? e.message : String(e)
}
