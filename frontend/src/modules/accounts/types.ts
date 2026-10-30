export type Plan = 'free' | 'premium' | 'api_key'
export type AccountState = 'in_use' | 'locked'
export type Lifecycle = 'active' | 'creating' | 'paying' | 'paid'

export type Account = {
  id: string
  platform: string
  email: string
  has_password: boolean
  plan: Plan
  state: AccountState
  usage: number
  lifecycle: Lifecycle
  used_since: string
  synced_at: string | null
}

export type Counts = Record<string, number>
