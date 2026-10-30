import { useSyncExternalStore } from 'react'

export type NotificationLevel = 'info' | 'success' | 'warning' | 'error'
export type AppNotification = {
  id: string
  level: NotificationLevel
  title: string
  message?: string
  ts: number
  read: boolean
}

const MAX = 50
let items: AppNotification[] = []
const listeners = new Set<() => void>()
const emit = () => listeners.forEach((l) => l())

/** In-memory notification centre (bell menu). Fed by `notification` realtime events and by modules. */
export const notifications = {
  push(n: Omit<AppNotification, 'id' | 'ts' | 'read'> & { id?: string }) {
    const id = n.id ?? crypto.randomUUID()
    if (items.some((i) => i.id === id)) return
    items = [{ ...n, id, ts: Date.now(), read: false }, ...items].slice(0, MAX)
    emit()
  },
  markAllRead() {
    items = items.map((i) => (i.read ? i : { ...i, read: true }))
    emit()
  },
  clear() {
    items = []
    emit()
  },
  subscribe(cb: () => void) {
    listeners.add(cb)
    return () => void listeners.delete(cb)
  },
  get: () => items,
}

export function useNotifications() {
  return useSyncExternalStore(notifications.subscribe, notifications.get)
}
