import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ChevronDown, ChevronUp, Filter, Square, Terminal } from 'lucide-react'
import { StatusBadge } from '@/modules/tasks'
import { Button } from '@/shared/components/ui/button'
import { cn } from '@/shared/lib/utils'
import { lineTone, TONE_CLASS } from '../lib'
import type { RunDetail } from '../types'

const ACTIVE = new Set(['pending', 'running'])

/** Live log of the run being looked at, under the canvas (like n8n's execution panel). */
export function RunConsole({
  detail,
  selectedNode,
  selectedLabel,
  open,
  onOpenChange,
  canStop,
  onStop,
}: {
  detail?: RunDetail
  selectedNode: string | null
  selectedLabel: string
  open: boolean
  onOpenChange: (open: boolean) => void
  canStop: boolean
  onStop: () => void
}) {
  const { t } = useTranslation()
  const [onlyNode, setOnlyNode] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const stick = useRef(true) // follow new lines until the user scrolls up

  const filtered = onlyNode && selectedNode ? (detail?.nodes[selectedNode]?.logs ?? []) : (detail?.logs ?? [])
  const running = !!detail && ACTIVE.has(detail.run.status)

  useEffect(() => {
    const el = box.current
    if (el && stick.current) el.scrollTop = el.scrollHeight
  }, [filtered.length, open])

  return (
    <div className={cn('flex shrink-0 flex-col border-t bg-card', open ? 'h-52' : 'h-10')}>
      <div className="flex h-10 shrink-0 items-center gap-2 px-3">
        <button type="button" onClick={() => onOpenChange(!open)} className="flex items-center gap-1.5 text-xs font-semibold" aria-expanded={open}>
          <Terminal className="size-3.5 text-muted-foreground" />
          {t('workflows.console.title')}
          {open ? <ChevronDown className="size-3.5" /> : <ChevronUp className="size-3.5" />}
        </button>
        {detail && <StatusBadge status={detail.run.status} />}
        {detail && detail.repeat !== 1 && detail.iteration > 0 && (
          <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-[11px] font-medium text-primary tabular-nums">
            {t('workflows.console.pass', { n: detail.iteration, total: detail.repeat === 0 ? '∞' : detail.repeat })}
          </span>
        )}
        {running && <span className="size-1.5 animate-pulse rounded-full bg-info" aria-hidden />}
        <div className="ml-auto flex items-center gap-1">
          {selectedNode && open && (
            <Button size="sm" variant={onlyNode ? 'secondary' : 'ghost'} className="h-7 text-[11px]" onClick={() => setOnlyNode((v) => !v)} title={selectedLabel}>
              <Filter /> {t('workflows.console.onlyStep')}
            </Button>
          )}
          {running && canStop && (
            <Button size="sm" variant="outline" className="h-7 text-[11px] text-destructive" onClick={onStop}>
              <Square /> {t('workflows.runs.stop')}
            </Button>
          )}
        </div>
      </div>
      {open && (
        <div
          ref={box}
          onScroll={(e) => {
            const el = e.currentTarget
            stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24
          }}
          className="min-h-0 flex-1 overflow-auto bg-muted/30 px-3 py-2 font-mono text-[11px] leading-5 dark:bg-black/30"
        >
          {!detail ? (
            <div className="text-muted-foreground">{t('workflows.console.empty')}</div>
          ) : filtered.length === 0 ? (
            <div className="flex items-center gap-2 text-muted-foreground">
              <span className="size-1.5 animate-pulse rounded-full bg-primary" /> {t('workflows.console.waiting')}
            </div>
          ) : (
            filtered.map((l) => (
              <div key={l.seq} className={cn('flex gap-3 break-all', TONE_CLASS[lineTone(l.line)])}>
                <span className="w-7 shrink-0 text-right text-muted-foreground/50 select-none tabular-nums">{l.seq}</span>
                <span>{l.line}</span>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  )
}
