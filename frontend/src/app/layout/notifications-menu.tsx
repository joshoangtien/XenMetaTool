import { useTranslation } from 'react-i18next'
import { Bell, CheckCircle2, Info, TriangleAlert, XCircle } from 'lucide-react'
import { notifications, useNotifications, type NotificationLevel } from '@/core/notifications'
import { relativeTime } from '@/shared/lib/format'
import { useNow } from '@/shared/hooks/use-now'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/shared/components/ui/dropdown-menu'

const ICONS: Record<NotificationLevel, { icon: typeof Info; cls: string }> = {
  info: { icon: Info, cls: 'text-info' },
  success: { icon: CheckCircle2, cls: 'text-success' },
  warning: { icon: TriangleAlert, cls: 'text-warning' },
  error: { icon: XCircle, cls: 'text-destructive' },
}

export function NotificationsMenu() {
  const { t, i18n } = useTranslation()
  const items = useNotifications()
  const unread = items.filter((i) => !i.read).length
  const now = useNow()

  return (
    <DropdownMenu onOpenChange={(open) => !open && notifications.markAllRead()}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" className="relative text-muted-foreground" aria-label={t('header.notifications')}>
          <Bell />
          {unread > 0 && (
            <span className="absolute -top-0.5 -right-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-primary px-1 text-[10px] font-semibold text-primary-foreground ring-2 ring-background tabular-nums">
              {unread > 9 ? '9+' : unread}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <div className="flex items-center justify-between pr-1">
          <DropdownMenuLabel>{t('header.notifications')}</DropdownMenuLabel>
          {items.length > 0 && (
            <Button variant="ghost" size="sm" className="h-7 text-xs text-muted-foreground" onClick={() => notifications.clear()}>
              {t('notifications.clear')}
            </Button>
          )}
        </div>
        <DropdownMenuSeparator />
        {items.length === 0 ? (
          <div className="px-2 py-6 text-center text-sm text-muted-foreground">{t('header.noNotifications')}</div>
        ) : (
          <ul className="max-h-80 overflow-y-auto">
            {items.map((n) => {
              const { icon: Icon, cls } = ICONS[n.level]
              return (
                <li key={n.id} className={cn('flex gap-2.5 rounded-md px-2 py-2', !n.read && 'bg-primary/5')}>
                  <Icon className={cn('mt-0.5 size-4 shrink-0', cls)} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium">{n.title}</div>
                    {n.message && <div className="line-clamp-2 text-xs text-muted-foreground">{n.message}</div>}
                  </div>
                  <span className="shrink-0 text-[10px] text-muted-foreground tabular-nums">
                    {relativeTime(new Date(n.ts).toISOString(), i18n.language, now) ?? '•'}
                  </span>
                </li>
              )
            })}
          </ul>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
