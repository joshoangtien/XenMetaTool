import { useState, type DragEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Search } from 'lucide-react'
import { useCan } from '@/core/auth'
import { Input } from '@/shared/components/ui/input'
import { cn } from '@/shared/lib/utils'
import { CATEGORIES, NODE_DEFS, type NodeDef } from '../nodes'

export const DRAG_TYPE = 'application/x-xenmeta-node'

export function Palette({ hasTrigger, onAdd }: { hasTrigger: boolean; onAdd: (type: string) => void }) {
  const { t } = useTranslation()
  const can = useCan()
  const [q, setQ] = useState('')
  const label = (d: NodeDef) => t(`workflows.nodes.${d.key}.label` as 'workflows.nodes.log.label')
  const desc = (d: NodeDef) => t(`workflows.nodes.${d.key}.desc` as 'workflows.nodes.log.desc')
  const needle = q.trim().toLowerCase()
  const visible = NODE_DEFS.filter((d) => !needle || `${label(d)} ${desc(d)} ${d.type}`.toLowerCase().includes(needle))

  const onDragStart = (e: DragEvent, type: string) => {
    e.dataTransfer.setData(DRAG_TYPE, type)
    e.dataTransfer.setData('text/plain', type) // fallback for webviews that drop the custom MIME type
    e.dataTransfer.effectAllowed = 'copy'
  }

  return (
    <div className="flex min-h-0 flex-col gap-3">
      <div className="relative">
        <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('workflows.palette.search')} className="h-8 pl-8 text-xs" aria-label={t('workflows.palette.search')} />
      </div>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto pr-1">
        {CATEGORIES.map((cat) => {
          const defs = visible.filter((d) => d.category === cat)
          if (!defs.length) return null
          return (
            <div key={cat}>
              <div className="mb-1.5 px-1 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">{t(`workflows.palette.${cat}`)}</div>
              <div className="space-y-1">
                {defs.map((d) => {
                  const blocked = (d.category === 'trigger' && hasTrigger) || (!!d.permission && !can(d.permission))
                  const Icon = d.icon
                  return (
                    <button
                      key={d.type}
                      type="button"
                      draggable={!blocked}
                      onDragStart={(e) => onDragStart(e, d.type)}
                      onClick={() => !blocked && onAdd(d.type)}
                      disabled={blocked}
                      title={blocked && d.category === 'trigger' ? t('workflows.palette.oneTrigger') : desc(d)}
                      className={cn(
                        'flex w-full items-center gap-2 rounded-lg border border-transparent p-1.5 text-left transition-colors',
                        blocked ? 'cursor-not-allowed opacity-45' : 'cursor-grab hover:border-border hover:bg-muted/60 active:cursor-grabbing',
                      )}
                    >
                      <span className={cn('grid size-7 shrink-0 place-items-center rounded-md', d.tone)}>
                        <Icon className="size-3.5" />
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate text-xs font-medium">{label(d)}</span>
                        <span className="block truncate text-[10px] text-muted-foreground">{desc(d)}</span>
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>
          )
        })}
      </div>
      <p className="px-1 text-[10px] leading-snug text-muted-foreground">{t('workflows.palette.hint')}</p>
    </div>
  )
}
