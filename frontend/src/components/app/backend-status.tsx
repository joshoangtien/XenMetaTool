import { useTranslation } from 'react-i18next'
import { AnimatePresence, motion } from 'motion/react'
import { api, type Health } from '@/lib/api'
import { cn } from '@/lib/utils'
import { usePoll } from '@/hooks/use-poll'

export function BackendStatus() {
  const { t } = useTranslation()
  const { data, error } = usePoll(() => api<Health>('/health'), 5000)
  const online = !!data && !error
  const state = online ? 'online' : error ? 'offline' : 'connecting'

  return (
    <div
      className={cn(
        'flex h-8 items-center gap-2 rounded-full border px-3 text-xs font-medium transition-colors',
        state === 'online' && 'border-success/25 bg-success/10 text-success',
        state === 'offline' && 'border-destructive/25 bg-destructive/10 text-destructive',
        state === 'connecting' && 'border-border bg-muted/50 text-muted-foreground',
      )}
    >
      <span className="relative flex size-2">
        {state !== 'offline' && (
          <span className={cn('absolute inset-0 animate-ping rounded-full opacity-60', online ? 'bg-success' : 'bg-muted-foreground')} />
        )}
        <span
          className={cn(
            'relative size-2 rounded-full',
            state === 'online' ? 'bg-success' : state === 'offline' ? 'bg-destructive' : 'bg-muted-foreground',
          )}
        />
      </span>
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={state}
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.15 }}
          className="hidden sm:inline"
        >
          {online
            ? t('header.backendOnline', { version: data.version })
            : state === 'offline'
              ? t('header.backendOffline')
              : t('header.backendConnecting')}
        </motion.span>
      </AnimatePresence>
    </div>
  )
}
