import { useTranslation } from 'react-i18next'
import { History } from 'lucide-react'
import { StatusBadge } from '@/modules/tasks'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { EmptyState } from '@/shared/components'
import { useNow } from '@/shared/hooks/use-now'
import { relativeTime } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { useRuns } from '../hooks'

export function RunsPanel({ workflowId, selected, onSelect }: { workflowId: string; selected: string | null; onSelect: (id: string | null) => void }) {
  const { t, i18n } = useTranslation()
  const now = useNow()
  const { data: runs = [], isPending } = useRuns(workflowId)

  if (isPending) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 3 }).map((_, i) => (
          <Skeleton key={i} className="h-14 rounded-xl" />
        ))}
      </div>
    )
  }
  if (!runs.length) return <EmptyState icon={History} title={t('workflows.runs.empty')} hint={t('workflows.runs.emptyHint')} />

  return (
    <div className="space-y-3">
      <ul className="space-y-1">
        {runs.map((r) => (
          <li key={r.id}>
            <button
              type="button"
              onClick={() => onSelect(selected === r.id ? null : r.id)}
              className={cn('w-full rounded-xl border p-2.5 text-left transition-colors', selected === r.id ? 'border-primary/40 bg-primary/8' : 'border-transparent hover:bg-muted/60')}
            >
              <div className="flex items-center justify-between gap-2">
                <StatusBadge status={r.status} />
                <span className="text-[11px] text-muted-foreground">{relativeTime(r.created_at, i18n.language, now) ?? t('workflows.justNow')}</span>
              </div>
              <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                <span>{t(`workflows.runs.trigger.${r.trigger}` as 'workflows.runs.trigger.manual')}</span>
                <span className="font-mono">{r.id}</span>
              </div>
              {r.error && <div className="mt-1 truncate text-[11px] text-destructive" title={r.error}>{r.error}</div>}
            </button>
          </li>
        ))}
      </ul>

      {selected && <p className="text-[11px] text-muted-foreground">{t('workflows.runs.pickNode')}</p>}
    </div>
  )
}
