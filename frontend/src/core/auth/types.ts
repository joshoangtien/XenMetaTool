export type Plan = {
  id: string
  expires_at: string | null
  features: string[]
  limits: Record<string, number | null>
}

export type Me = {
  id: string
  email: string
  name: string
  email_verified: boolean
  roles: string[]
  /** expanded permission codes — check with `can()` */
  permissions: string[]
  plan: Plan
  created_at: string
}

export type SessionResponse = {
  access_token: string
  expires_in: number
  refresh_token?: string
  session_id: string
  user: Me
}

export type AuthConfig = {
  registration_open: boolean
  has_users: boolean
  mail_enabled: boolean
  require_email_verification: boolean
}
