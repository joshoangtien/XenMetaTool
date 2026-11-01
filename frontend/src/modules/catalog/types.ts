export type TypeRow = { key: string; label: string; color: string; position: number }
export type CategoryRow = { id: string; platform: string; name: string; position: number }
export type Catalog = { types: TypeRow[]; categories: CategoryRow[] }
export type PlatformRow = { key: string; label: string; color: string; url: string; billing_url: string; credentials: string[]; actions: { id: string }[] }

export type PlatformBody = Omit<PlatformRow, 'actions'> & { position: number }
export type TypeBody = TypeRow
export type CategoryBody = { platform: string; name: string; position: number }

export const CREDENTIAL_KINDS = ['password', 'totp_secret', 'recovery_email', 'cookie', 'access_token', 'refresh_token', 'session_token', 'api_key'] as const
