import { useRef } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { env } from '@/core/env'
import { notifications, type NotificationLevel } from '@/core/notifications'
import { useRealtimeEvent } from '@/core/realtime'
import { modules } from '@/modules'

type Hello = { version: string; instance: string }
/** `code` lets the UI localize server messages: `notifications.codes.<code>`, falling back to `message`. */
type Notice = { level?: NotificationLevel; title: string; message?: string; code?: string }

// Every module's realtime hook is mounted once, independent of the visible route.
const realtimeModules = modules.flatMap((m) => (m.useRealtime ? [{ id: m.id, useRealtime: m.useRealtime }] : []))

function ModuleRealtime({ useRealtime }: { useRealtime: () => void }) {
  useRealtime()
  return null
}

/** Cross-cutting realtime: resync after reconnect, version-update notice, notifications → bell + toast. */
export function RealtimeBridge() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const seen = useRef<Hello | null>(null)

  useRealtimeEvent<Hello>('system.hello', ({ data }) => {
    const prev = seen.current
    seen.current = data
    // reconnected: events may have been missed while offline → refetch everything active
    if (prev) void qc.invalidateQueries()
    const upgraded = prev ? prev.version !== data.version : data.version !== env.appVersion
    if (upgraded) {
      toast(t('update.title'), {
        id: 'app-update',
        description: t('update.desc', { version: data.version }),
        duration: Infinity,
        action: { label: t('update.reload'), onClick: () => window.location.reload() },
      })
    }
  })

  useRealtimeEvent<Notice>('notification', ({ id, data }) => {
    const level = data.level ?? 'info'
    const codes: Record<string, string> = t('notifications.codes', { returnObjects: true })
    const message = (data.code && codes[data.code]) || data.message
    notifications.push({ id, level, title: data.title, message })
    const show = level === 'error' ? toast.error : level === 'success' ? toast.success : level === 'warning' ? toast.warning : toast
    show(data.title, { description: message })
  })

  return realtimeModules.map(({ id, useRealtime }) => <ModuleRealtime key={id} useRealtime={useRealtime} />)
}
