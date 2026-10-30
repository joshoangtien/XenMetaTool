import { api } from '@/core/api'

export type KeyStatus = 'active' | 'used' | 'expired' | 'revoked'
export type LicenseKeyRow = {
  id: string
  display: string
  plan: string
  duration_days: number | null
  max_uses: number
  uses: number
  expires_at: string | null
  revoked_at: string | null
  note: string
  created_at: string
  status: KeyStatus
}
export type PlanInfo = { id: string; rank: number; features: string[]; limits: Record<string, number | null> }
export type GenerateBody = { plan: string; duration_days: number | null; max_uses: number; count: number; expires_at: string | null; note: string }

export const licensesApi = {
  list: (status: string) => api<{ items: LicenseKeyRow[]; total: number }>(`/licenses?limit=200&status=${encodeURIComponent(status)}`),
  plans: () => api<PlanInfo[]>('/licenses/plans'),
  generate: (body: GenerateBody) => api<{ keys: string[]; items: LicenseKeyRow[] }>('/licenses', { method: 'POST', json: body }),
  revoke: (id: string) => api<LicenseKeyRow>(`/licenses/${encodeURIComponent(id)}/revoke`, { method: 'POST' }),
}
