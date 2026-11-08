import { useRef, useState, type ChangeEvent } from 'react'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Copy, Download, Loader2, MoreHorizontal, Pencil, Play, Plus, Trash2, Upload, Workflow as WorkflowIcon } from 'lucide-react'
import { useCan } from '@/core/auth'
import { saveFile } from '@/core/platform'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/shared/components/ui/dropdown-menu'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Switch } from '@/shared/components/ui/switch'
import { EmptyState, item, PageHeader } from '@/shared/components'
import { useNow } from '@/shared/hooks/use-now'
import { relativeTime } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { workflowsApi } from '../api'
import { useWorkflowActions, useWorkflows } from '../hooks'
import { exportable, parseImport, TEMPLATES } from '../lib'
import { nodeDef } from '../nodes'
import type { WorkflowSummary } from '../types'

const MotionCard = motion.create(Card)

const STATUS_TONE: Record<string, string> = {
  done: 'bg-success',
  failed: 'bg-destructive',
  stopped: 'bg-warning',
}

function NewDialog({ open, onOpenChange, onCreated }: { open: boolean; onOpenChange: (v: boolean) => void; onCreated: (id: string) => void }) {
  const { t } = useTranslation()
  const { create } = useWorkflowActions()
  const [name, setName] = useState('')
  const [template, setTemplate] = useState<(typeof TEMPLATES)[number]['key']>('blank')

  const submit = () => {
    const tpl = TEMPLATES.find((x) => x.key === template)!
    create.mutate(
      { ...structuredClone(tpl.body), name: name.trim() || t(`workflows.templates.${template}.name`), enabled: false },
      {
        onSuccess: (w) => {
          onOpenChange(false)
          setName('')
          onCreated(w.id)
        },
      },
    )
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('workflows.newTitle')}</DialogTitle>
          <DialogDescription>{t('workflows.newDesc')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-1.5">
          <Label htmlFor="wf-new-name">{t('workflows.name')}</Label>
          <Input id="wf-new-name" value={name} onChange={(e) => setName(e.target.value)} placeholder={t(`workflows.templates.${template}.name`)} maxLength={200} />
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {TEMPLATES.map((tpl) => {
            const Icon = nodeDef(tpl.body.nodes[0].type)?.icon ?? WorkflowIcon
            return (
              <button
                key={tpl.key}
                type="button"
                onClick={() => setTemplate(tpl.key)}
                className={cn(
                  'rounded-xl border p-3 text-left transition-colors',
                  template === tpl.key ? 'border-primary bg-primary/8 ring-2 ring-primary/20' : 'hover:bg-muted/60',
                )}
              >
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Icon className="size-4 text-primary" /> {t(`workflows.templates.${tpl.key}.name`)}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">{t(`workflows.templates.${tpl.key}.desc`)}</p>
              </button>
            )
          })}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('workflows.cancel')}
          </Button>
          <Button onClick={submit} disabled={create.isPending}>
            {create.isPending ? <Loader2 className="animate-spin" /> : <Plus />} {t('workflows.create')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function WorkflowCard({ wf, onOpen }: { wf: WorkflowSummary; onOpen: () => void }) {
  const { t, i18n } = useTranslation()
  const can = useCan()
  const now = useNow()
  const actions = useWorkflowActions()
  const def = nodeDef(wf.trigger)
  const Icon = def?.icon ?? WorkflowIcon
  const automatic = wf.trigger !== 'trigger.manual'

  const exportFile = async () => {
    const full = await workflowsApi.get(wf.id)
    const blob = new Blob([JSON.stringify(exportable(full), null, 2)], { type: 'application/json' })
    await saveFile(blob, `${wf.name.replace(/[^\w-]+/g, '_') || 'workflow'}.json`)
  }
  const remove = () => {
    if (window.confirm(t('workflows.confirmDelete', { name: wf.name }))) actions.remove.mutate(wf.id)
  }

  return (
    <MotionCard variants={item} className="group gap-0 rounded-2xl p-0 shadow-soft transition-shadow hover:shadow-md">
      <button type="button" onClick={onOpen} className="flex items-start gap-3 rounded-t-2xl p-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <div className={cn('grid size-10 shrink-0 place-items-center rounded-xl', def?.tone ?? 'bg-muted')}>
          <Icon className="size-5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate font-medium">{wf.name}</div>
          <div className="mt-0.5 text-xs text-muted-foreground">
            {def ? t(`workflows.nodes.${def.key}.label` as 'workflows.nodes.manual.label') : wf.trigger}
            {wf.schedule_minutes ? ` · ${t('workflows.everyMinutes', { count: wf.schedule_minutes })}` : ''}
            {' · '}
            {t('workflows.nodeCount', { count: wf.node_count })}
          </div>
          {wf.description && <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">{wf.description}</p>}
        </div>
      </button>
      <div className="flex items-center gap-2 border-t px-4 py-2.5">
        <div className="flex min-w-0 flex-1 items-center gap-1.5 text-[11px] text-muted-foreground">
          {wf.last_run_at ? (
            <>
              <span className={cn('size-1.5 shrink-0 rounded-full', STATUS_TONE[wf.last_status ?? ''] ?? 'bg-muted-foreground')} />
              <span className="truncate">
                {t(`workflows.lastStatus.${wf.last_status ?? 'done'}` as 'workflows.lastStatus.done')} · {relativeTime(wf.last_run_at, i18n.language, now) ?? t('workflows.justNow')}
              </span>
            </>
          ) : (
            t('workflows.neverRun')
          )}
        </div>
        {automatic && can('workflows.write') && (
          <Switch
            checked={wf.enabled}
            onCheckedChange={(enabled) => actions.setEnabled.mutate({ id: wf.id, enabled })}
            aria-label={wf.enabled ? t('workflows.active') : t('workflows.inactive')}
          />
        )}
        {can('workflows.run') && (
          <Button size="icon-sm" variant="ghost" onClick={() => actions.run.mutate({ id: wf.id })} disabled={actions.run.isPending} aria-label={t('workflows.run')}>
            <Play />
          </Button>
        )}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button size="icon-sm" variant="ghost" aria-label={t('workflows.more')}>
              <MoreHorizontal />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={onOpen}>
              <Pencil /> {can('workflows.write') ? t('workflows.edit') : t('workflows.view')}
            </DropdownMenuItem>
            {can('workflows.write') && (
              <DropdownMenuItem onSelect={() => actions.duplicate.mutate(wf.id)}>
                <Copy /> {t('workflows.duplicate')}
              </DropdownMenuItem>
            )}
            <DropdownMenuItem onSelect={() => void exportFile()}>
              <Download /> {t('workflows.export')}
            </DropdownMenuItem>
            {can('workflows.write') && (
              <>
                <DropdownMenuSeparator />
                <DropdownMenuItem variant="destructive" onSelect={remove}>
                  <Trash2 /> {t('workflows.delete')}
                </DropdownMenuItem>
              </>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </MotionCard>
  )
}

export function WorkflowList({ onOpen }: { onOpen: (id: string) => void }) {
  const { t } = useTranslation()
  const can = useCan()
  const { data: list = [], isPending } = useWorkflows()
  const { create } = useWorkflowActions()
  const [newOpen, setNewOpen] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    const body = parseImport(await file.text(), file.name.replace(/\.json$/i, ''))
    if (!body) {
      toast.error(t('workflows.importInvalid'))
      return
    }
    create.mutate(body, { onSuccess: (w) => (toast.success(t('workflows.imported')), onOpen(w.id)) })
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader
        title={t('workflows.title')}
        description={t('workflows.subtitle')}
        actions={
          can('workflows.write') && (
            <>
              <input ref={fileRef} type="file" accept="application/json,.json" className="hidden" onChange={(e) => void onFile(e)} aria-label={t('workflows.import')} />
              <Button variant="outline" onClick={() => fileRef.current?.click()}>
                <Upload /> {t('workflows.import')}
              </Button>
              <Button onClick={() => setNewOpen(true)} className="rounded-xl shadow-md shadow-primary/25">
                <Plus /> {t('workflows.create')}
              </Button>
            </>
          )
        }
      />
      {isPending ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-[132px] rounded-2xl" />
          ))}
        </div>
      ) : list.length === 0 ? (
        <Card className="rounded-2xl shadow-soft">
          <EmptyState
            icon={WorkflowIcon}
            title={t('workflows.empty')}
            hint={t('workflows.emptyHint')}
            action={
              can('workflows.write') && (
                <Button size="sm" variant="outline" onClick={() => setNewOpen(true)}>
                  <Plus /> {t('workflows.create')}
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {list.map((wf) => (
            <WorkflowCard key={wf.id} wf={wf} onOpen={() => onOpen(wf.id)} />
          ))}
        </div>
      )}
      <NewDialog open={newOpen} onOpenChange={setNewOpen} onCreated={onOpen} />
    </div>
  )
}
