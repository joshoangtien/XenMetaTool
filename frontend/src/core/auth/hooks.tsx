import { useSyncExternalStore, type ReactNode } from 'react'
import { session, type SessionState } from './session'

export function useSession(): SessionState {
  return useSyncExternalStore(session.subscribe, session.get)
}

export function useMe() {
  const s = useSession()
  return s.status === 'authenticated' ? s.user : null
}

/** UI gate only — the backend enforces every permission again. */
export function useCan() {
  const me = useMe()
  return (permission: string) => !!me?.permissions.includes(permission)
}

export function Can({ permission, children, fallback = null }: { permission: string; children: ReactNode; fallback?: ReactNode }) {
  return useCan()(permission) ? children : fallback
}
