import { api } from '@/core/api'
import type { Me } from '@/core/auth'

export type SessionRow = { id: string; user_agent: string; ip: string; created_at: string; last_used_at: string; current: boolean }

export const profileApi = {
  update: (name: string) => api<Me>('/auth/me', { method: 'PATCH', json: { name } }),
  changePassword: (current_password: string, new_password: string) =>
    api('/auth/password/change', { method: 'POST', json: { current_password, new_password } }),
  resendVerification: () => api('/auth/email/resend', { method: 'POST' }),
  sessions: () => api<SessionRow[]>('/auth/sessions'),
  revoke: (id: string) => api(`/auth/sessions/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  revokeOthers: () => api<{ revoked: number }>('/auth/sessions/revoke-others', { method: 'POST' }),
  redeem: (key: string) => api<{ plan: string; plan_expires_at: string | null }>('/licenses/redeem', { method: 'POST', json: { key } }),
}

/** "Chrome on Windows" from a user-agent, good enough for a session list. */
export function describeAgent(ua: string): string | null {
  if (!ua) return null
  const browser = /Edg\//.test(ua) ? 'Edge' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : null
  const os = /Windows/.test(ua) ? 'Windows' : /Mac OS X/.test(ua) ? 'macOS' : /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iOS' : /Linux/.test(ua) ? 'Linux' : null
  return [browser, os].filter(Boolean).join(' · ') || ua.slice(0, 40)
}
