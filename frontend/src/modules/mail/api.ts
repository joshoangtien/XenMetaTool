import { api } from '@/core/api'
import type { Mailbox, MailMessage, MailMessageDetail } from './types'

const enc = encodeURIComponent

export const mailApi = {
  domains: () => api<string[]>('/mail/domains'),
  list: () => api<Mailbox[]>('/mail/boxes'),
  get: (id: string) => api<Mailbox>(`/mail/boxes/${enc(id)}`),
  create: (body: { domain: string; local_part?: string }) => api<Mailbox>('/mail/boxes', { method: 'POST', json: body }),
  update: (id: string, body: { note?: string; domain?: string }) => api<Mailbox>(`/mail/boxes/${enc(id)}`, { method: 'PATCH', json: body }),
  remove: (id: string) => api(`/mail/boxes/${enc(id)}`, { method: 'DELETE' }),
  refresh: (id: string) => api<Mailbox & { added: number }>(`/mail/boxes/${enc(id)}/refresh`, { method: 'POST', timeoutMs: 45_000 }),
  messages: (id: string) => api<MailMessage[]>(`/mail/boxes/${enc(id)}/messages`),
  message: (id: string, mid: string) => api<MailMessageDetail>(`/mail/boxes/${enc(id)}/messages/${enc(mid)}`),
  updateMessage: (id: string, mid: string, body: { read?: boolean; starred?: boolean }) =>
    api<MailMessage>(`/mail/boxes/${enc(id)}/messages/${enc(mid)}`, { method: 'PATCH', json: body }),
  share: (id: string) => api<{ share_url: string }>(`/mail/boxes/${enc(id)}/share`, { method: 'POST' }),
  unshare: (id: string) => api(`/mail/boxes/${enc(id)}/share`, { method: 'DELETE' }),
}

/** Guest access: the key goes in a header (never in the request URL, so not in server logs). */
export const sharedApi = (key: string) => {
  const headers = { 'X-Share-Key': key }
  return {
    get: () => api<Mailbox>('/mail/shared', { headers }),
    refresh: () => api<Mailbox & { added: number }>('/mail/shared/refresh', { method: 'POST', headers, timeoutMs: 45_000 }),
    messages: () => api<MailMessage[]>('/mail/shared/messages', { headers }),
    message: (mid: string) => api<MailMessageDetail>(`/mail/shared/messages/${enc(mid)}`, { headers }),
  }
}

export const mailKeys = {
  all: ['mail'] as const,
  domains: ['mail', 'domains'] as const,
  boxes: ['mail', 'boxes'] as const,
  messages: (id: string) => ['mail', 'messages', id] as const,
  shared: (key: string) => ['mail', 'shared', key] as const,
}
