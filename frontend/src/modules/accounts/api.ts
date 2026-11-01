import { api, ApiError, apiFetch } from '@/core/api'
import type { Account, Catalog, Counts, CredentialKind, AccountPatch, BulkUpdate, ExportBody, ImportBody, ImportPreview, ImportResult, ImportSource, NewAccount, Platform } from './types'

const enc = encodeURIComponent
const TRANSFER_TIMEOUT = 120_000 // a file can hold thousands of accounts

export const accountsApi = {
  list: (platform: string) => api<Account[]>(platform === 'all' ? '/accounts' : `/accounts?platform=${enc(platform)}`),
  counts: () => api<Counts>('/accounts/counts'),
  platforms: () => api<Platform[]>('/accounts/platforms'),
  catalog: () => api<Catalog>('/accounts/catalog'),
  create: (body: NewAccount) => api<Account>('/accounts', { method: 'POST', json: body }),
  credential: (id: string, kind: CredentialKind) => api<{ value: string }>(`/accounts/${enc(id)}/credentials/${kind}`),
  runAction: ({ id, action }: { id: string; action: string }) =>
    api<{ account: Account; message: string }>(`/accounts/${enc(id)}/actions/${enc(action)}`, { method: 'POST' }),
  bulkAction: ({ action, ids, language }: { action: string; ids: string[]; language: string }) =>
    api<{ tasks: { id: string }[]; skipped: number }>(`/accounts/actions/${enc(action)}`, { method: 'POST', json: { ids, language } }),
  export: async (json: ExportBody) => {
    const res = await apiFetch('/accounts/export', { method: 'POST', json, timeoutMs: TRANSFER_TIMEOUT })
    if (!res.ok) throw new ApiError(res.status, res.statusText)
    return res.blob()
  },
  previewImport: (json: ImportSource) => api<ImportPreview>('/accounts/import/preview', { method: 'POST', json, timeoutMs: TRANSFER_TIMEOUT }),
  import: (json: ImportBody) => api<ImportResult>('/accounts/import', { method: 'POST', json, timeoutMs: TRANSFER_TIMEOUT }),
  patch: ({ id, ...json }: AccountPatch & { id: string }) => api<Account>(`/accounts/${enc(id)}`, { method: 'PATCH', json }),
  bulkUpdate: (json: BulkUpdate) => api<{ updated: number }>('/accounts/bulk-update', { method: 'POST', json }),
  totp: (id: string) => api<{ code: string; remaining: number }>(`/accounts/${enc(id)}/totp`),
  logout: (id: string) => api<Account>(`/accounts/${enc(id)}/logout`, { method: 'POST' }),
  remove: (ids: string[]) => api<{ deleted: number }>('/accounts/delete', { method: 'POST', json: { ids } }),
}

export const accountKeys = {
  all: ['accounts'] as const,
  list: (platform: string) => [...accountKeys.all, 'list', platform] as const,
  counts: () => [...accountKeys.all, 'counts'] as const,
  // not under `all`: account events invalidate that, and the plugin list doesn't change with them
  platforms: () => ['account-platforms'] as const,
  catalog: () => ['account-catalog'] as const,
}
