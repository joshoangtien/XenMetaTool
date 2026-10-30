// In Tauri (production) the page is served from tauri://, so call the backend directly.
// In the browser dev server, '/api' is proxied by Vite.
const isTauri = '__TAURI_INTERNALS__' in window
export const API_BASE = isTauri && !import.meta.env.DEV ? 'http://127.0.0.1:18600' : ''

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.json() as Promise<T>
}

export type Health = { status: string; version: string }

export type Account = {
  id: string
  platform: string
  email: string
  has_password: boolean
  plan: 'free' | 'premium' | 'api_key'
  state: 'in_use' | 'locked'
  usage: number
  lifecycle: 'active' | 'creating' | 'paying' | 'paid'
  used_since: string
  synced_at: string | null
}

export type TaskStatus = 'pending' | 'running' | 'done' | 'failed' | 'stopped'

export type Task = {
  id: string
  name: string
  status: TaskStatus
  progress: number
  created_at: string
}
