import { useQuery } from '@tanstack/react-query'
import { api } from '@/core/api'
import type { AuthConfig } from '@/core/auth'

export const authApi = {
  config: () => api<AuthConfig>('/auth/config'),
  register: (body: { email: string; password: string; name: string }) =>
    api<{ id: string; email_verification_sent: boolean }>('/auth/register', { method: 'POST', json: body }),
  forgot: (email: string) => api('/auth/password/forgot', { method: 'POST', json: { email } }),
  reset: (token: string, password: string) => api('/auth/password/reset', { method: 'POST', json: { token, password } }),
  verify: (token: string) => api('/auth/email/verify', { method: 'POST', json: { token } }),
}

export function useAuthConfig() {
  return useQuery({ queryKey: ['auth', 'config'], queryFn: authApi.config, staleTime: 60_000 })
}
