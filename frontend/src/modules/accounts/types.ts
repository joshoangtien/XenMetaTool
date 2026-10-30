export type Plan = 'free' | 'premium' | 'api_key'
export type AccountState = 'in_use' | 'locked'
export type Lifecycle = 'active' | 'creating' | 'paying' | 'paid'
export type Validity = 'unknown' | 'valid' | 'expired' | 'invalid' | 'banned'
export const VALIDITIES: readonly Validity[] = ['valid', 'expired', 'invalid', 'banned', 'unknown']
export type CredentialKind = 'password' | 'totp_secret' | 'recovery_email' | 'access_token' | 'refresh_token' | 'session_token' | 'api_key' | 'cookie'

export type Account = {
  id: string
  platform: string
  email: string
  has_password: boolean
  credentials: CredentialKind[]
  plan: Plan
  state: AccountState
  usage: number
  lifecycle: Lifecycle
  used_since: string
  synced_at: string | null
  validity: Validity
  status_reason: string | null
  expires_at: string | null
  checked_at: string | null
  last_alive_at: string | null
  check_error: string | null
  tags: string[]
  note: string
}

export type PlatformAction = { id: string; labels: Record<string, string> }

/** Served by the backend's plugin registry, so a new platform needs no change here. */
export type Platform = {
  key: string
  label: string
  color: string
  url: string
  billing_url: string
  credentials: CredentialKind[]
  actions: PlatformAction[]
}

export type NewAccount = { platform: string; email: string; plan: Plan; credentials: Partial<Record<CredentialKind, string>> }
export type AccountPatch = { validity?: Validity; status_reason?: string; tags?: string[]; note?: string }
export type BulkUpdate = { ids: string[]; validity?: Validity; add_tags?: string[]; remove_tags?: string[] }

export type Counts = Record<string, number>

export type FileFormat = 'json' | 'csv' | 'lines'
export type OnDuplicate = 'skip' | 'update'
export type ExportBody = { format: FileFormat; ids?: string[]; platform?: string; include_secrets: boolean }
export type ImportSource = { format: FileFormat; content: string; columns?: string[]; separator?: string; platform?: string }
export type ImportBody = ImportSource & { on_duplicate: OnDuplicate }

export type ImportPreview = {
  total: number
  new: number
  duplicates: number
  invalid: number
  errors: { line: number; message: string }[]
  ignored_columns: string[]
  limit: number | null
}

export type ImportResult = { created: number; updated: number; skipped: number; invalid: number }

export type SortMode = 'recent' | 'stalest'
