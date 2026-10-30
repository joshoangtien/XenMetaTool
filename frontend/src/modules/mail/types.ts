export type Mailbox = {
  id: string
  address: string
  local_part: string
  domain: string
  provider: string
  created_at: string
  last_checked_at: string | null
  total: number
  unread: number
  /** owner-only fields */
  note?: string
  share_url?: string | null
}

export type MailMessage = {
  id: string
  provider_id: string
  sender: string
  subject: string
  excerpt: string
  received_at: string
  read: boolean
  starred: boolean
  is_verification: boolean
  code: string | null
}

export type MailMessageDetail = MailMessage & { body: string | null }
export type MailFilter = 'all' | 'unread' | 'starred' | 'verification'
