import { useTranslation } from 'react-i18next'
import { Badge } from '@/shared/components/ui/badge'
import { cn } from '@/shared/lib/utils'
import type { TaskStatus } from '../types'

const statusStyle: Record<TaskStatus, string> = {
  pending: 'border-border bg-muted text-muted-foreground',
  running: 'border-info/25 bg-info/10 text-info',
  done: 'border-success/25 bg-success/10 text-success',
  failed: 'border-destructive/25 bg-destructive/10 text-destructive',
  stopped: 'border-warning/25 bg-warning/10 text-warning',
}

export function StatusBadge({ status }: { status: TaskStatus }) {
  const { t } = useTranslation()
  return (
    <Badge variant="outline" className={cn('gap-1.5', statusStyle[status])}>
      <span className={cn('size-1.5 rounded-full bg-current', status === 'running' && 'animate-pulse')} />
      {t(`tasks.status.${status}`)}
    </Badge>
  )
}
