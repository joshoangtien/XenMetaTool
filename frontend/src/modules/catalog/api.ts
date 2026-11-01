import { api } from '@/core/api'
import type { Catalog, CategoryBody, PlatformBody, PlatformRow, TypeBody } from './types'

const enc = encodeURIComponent
const json = (method: 'POST' | 'PUT', body: unknown) => ({ method, json: body })

export const catalogApi = {
  read: () => api<Catalog>('/accounts/catalog'),
  platforms: () => api<PlatformRow[]>('/accounts/platforms'),
  createPlatform: (b: PlatformBody) => api('/accounts/catalog/platforms', json('POST', b)),
  updatePlatform: (b: PlatformBody) => api(`/accounts/catalog/platforms/${enc(b.key)}`, json('PUT', b)),
  deletePlatform: (key: string) => api(`/accounts/catalog/platforms/${enc(key)}`, { method: 'DELETE' }),
  createType: (b: TypeBody) => api('/accounts/catalog/types', json('POST', b)),
  updateType: (b: TypeBody) => api(`/accounts/catalog/types/${enc(b.key)}`, json('PUT', b)),
  deleteType: (key: string) => api(`/accounts/catalog/types/${enc(key)}`, { method: 'DELETE' }),
  createCategory: (b: CategoryBody) => api('/accounts/catalog/categories', json('POST', b)),
  updateCategory: ({ id, ...b }: CategoryBody & { id: string }) => api(`/accounts/catalog/categories/${enc(id)}`, json('PUT', b)),
  deleteCategory: (id: string) => api(`/accounts/catalog/categories/${enc(id)}`, { method: 'DELETE' }),
}

export const catalogKeys = {
  all: ['catalog'] as const,
  read: () => [...catalogKeys.all, 'read'] as const,
  platforms: () => [...catalogKeys.all, 'platforms'] as const,
}
