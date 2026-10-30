import { api, ApiError, apiFetch } from '@/core/api'
import type { Account, Counts, CredentialKind, ExportBody, ImportBody, ImportPreview, ImportResult, NewAccount, Platform } from './types'

const enc = encodeURIComponent
const TRANSFER_TIMEOUT = 120_000 // a file can hold thousands of accounts

export const accountsApi = {
  list: (platform: string) => api<Account[]>(platform === 'all' ? '/accounts' : `/accounts?platform=${enc(platform)}`),
  counts: () => api<Counts>('/accounts/counts'),
  platforms: () => api<Platform[]>('/accounts/platforms'),
  create: (body: NewAccount) => api<Account>('/accounts', { method: 'POST', json: body }),
  credential: (id: string, kind: CredentialKind) => api<{ value: string }>(`/accounts/${enc(id)}/credentials/${kind}`),
  runAction: ({ id, action }: { id: string; action: string }) =>
    api<{ account: Account; message: string }>(`/accounts/${enc(id)}/actions/${enc(action)}`, { method: 'POST' }),
  export: async (json: ExportBody) => {
    const res = await apiFetch('/accounts/export', { method: 'POST', json, timeoutMs: TRANSFER_TIMEOUT })
    if (!res.ok) throw new ApiError(res.status, res.statusText)
    return res.blob()
  },
  previewImport: ({ format, content }: Pick<ImportBody, 'format' | 'content'>) =>
    api<ImportPreview>('/accounts/import/preview', { method: 'POST', json: { format, content }, timeoutMs: TRANSFER_TIMEOUT }),
  import: (json: ImportBody) => api<ImportResult>('/accounts/import', { method: 'POST', json, timeoutMs: TRANSFER_TIMEOUT }),
  logout: (id: string) => api<Account>(`/accounts/${enc(id)}/logout`, { method: 'POST' }),
  remove: (ids: string[]) => api<{ deleted: number }>('/accounts/delete', { method: 'POST', json: { ids } }),
}

export const accountKeys = {
  all: ['accounts'] as const,
  list: (platform: string) => [...accountKeys.all, 'list', platform] as const,
  counts: () => [...accountKeys.all, 'counts'] as const,
  platforms: () => [...accountKeys.all, 'platforms'] as const,
}
