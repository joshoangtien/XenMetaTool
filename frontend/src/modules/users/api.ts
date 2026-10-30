import { api } from '@/core/api'

export type AdminUser = {
  id: string
  email: string
  name: string
  is_active: boolean
  email_verified: boolean
  roles: string[]
  plan: string
  plan_expires_at: string | null
  created_at: string
  last_login_at: string | null
}
export type RoleRow = { id: string; name: string; description: string; is_system: boolean; permissions: string[]; users: number }
export type PermissionRow = { code: string; description: string }

const enc = encodeURIComponent

export const usersApi = {
  list: (q: string) => api<{ items: AdminUser[]; total: number }>(`/users?limit=200&q=${enc(q)}`),
  create: (body: { email: string; name: string; password: string; roles: string[] }) => api<AdminUser>('/users', { method: 'POST', json: body }),
  update: (id: string, body: Partial<Pick<AdminUser, 'name' | 'is_active' | 'roles'>>) =>
    api<AdminUser>(`/users/${enc(id)}`, { method: 'PATCH', json: body }),
  setPassword: (id: string, password: string) => api(`/users/${enc(id)}/password`, { method: 'POST', json: { password } }),
  revokeSessions: (id: string) => api<{ revoked: number }>(`/users/${enc(id)}/sessions/revoke`, { method: 'POST' }),
  roles: () => api<RoleRow[]>('/roles'),
  permissions: () => api<PermissionRow[]>('/permissions'),
  saveRole: (id: string | null, body: { name: string; description: string; permissions: string[] }) =>
    id ? api<RoleRow>(`/roles/${enc(id)}`, { method: 'PUT', json: body }) : api<RoleRow>('/roles', { method: 'POST', json: body }),
  deleteRole: (id: string) => api(`/roles/${enc(id)}`, { method: 'DELETE' }),
}

export const userKeys = { users: (q: string) => ['users', q] as const, roles: ['roles'] as const, permissions: ['permissions'] as const }

/** Group permission codes by module prefix: { accounts: [...], tasks: [...] } */
export function groupPermissions(perms: PermissionRow[]) {
  const groups = new Map<string, PermissionRow[]>()
  for (const p of perms) {
    const mod = p.code.split('.')[0]
    groups.set(mod, [...(groups.get(mod) ?? []), p])
  }
  return [...groups.entries()]
}
