import { api } from '@/core/api'
import type { Account, Counts } from './types'

const enc = encodeURIComponent

export const accountsApi = {
  list: (platform: string) => api<Account[]>(platform === 'all' ? '/accounts' : `/accounts?platform=${enc(platform)}`),
  counts: () => api<Counts>('/accounts/counts'),
  password: (id: string) => api<{ password: string }>(`/accounts/${enc(id)}/password`),
  sync: (id: string) => api<Account>(`/accounts/${enc(id)}/sync`, { method: 'POST' }),
  logout: (id: string) => api<Account>(`/accounts/${enc(id)}/logout`, { method: 'POST' }),
  remove: (ids: string[]) => api<{ deleted: number }>('/accounts/delete', { method: 'POST', json: { ids } }),
}

export const accountKeys = {
  all: ['accounts'] as const,
  list: (platform: string) => [...accountKeys.all, 'list', platform] as const,
  counts: () => [...accountKeys.all, 'counts'] as const,
}
