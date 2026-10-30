import { api } from '@/core/api'
import type { Account, Counts, CredentialKind, NewAccount, Platform } from './types'

const enc = encodeURIComponent

export const accountsApi = {
  list: (platform: string) => api<Account[]>(platform === 'all' ? '/accounts' : `/accounts?platform=${enc(platform)}`),
  counts: () => api<Counts>('/accounts/counts'),
  platforms: () => api<Platform[]>('/accounts/platforms'),
  create: (body: NewAccount) => api<Account>('/accounts', { method: 'POST', json: body }),
  credential: (id: string, kind: CredentialKind) => api<{ value: string }>(`/accounts/${enc(id)}/credentials/${kind}`),
  runAction: ({ id, action }: { id: string; action: string }) =>
    api<{ account: Account; message: string }>(`/accounts/${enc(id)}/actions/${enc(action)}`, { method: 'POST' }),
  logout: (id: string) => api<Account>(`/accounts/${enc(id)}/logout`, { method: 'POST' }),
  remove: (ids: string[]) => api<{ deleted: number }>('/accounts/delete', { method: 'POST', json: { ids } }),
}

export const accountKeys = {
  all: ['accounts'] as const,
  list: (platform: string) => [...accountKeys.all, 'list', platform] as const,
  counts: () => [...accountKeys.all, 'counts'] as const,
  platforms: () => [...accountKeys.all, 'platforms'] as const,
}
