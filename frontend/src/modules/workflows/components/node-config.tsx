import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Braces, Copy, Plus, Trash2, X } from 'lucide-react'
import { copyText } from '@/core/platform'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Switch } from '@/shared/components/ui/switch'
import { cn } from '@/shared/lib/utils'
import { usePlatforms } from '../hooks'
import { isTrigger, nodeDef, type FieldDef } from '../nodes'
import type { NodeReport, OnError, WfNode } from '../types'

type KV = { key: string; value: unknown }
const NONE = '__none__' // Radix Select can't hold an empty value

const textareaClass =
  'w-full min-h-[72px] rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30'

const asText = (v: unknown) => (v === undefined || v === null ? '' : typeof v === 'string' ? v : JSON.stringify(v))

function KeyValueEditor({ id, value, onChange }: { id: string; value: KV[]; onChange: (v: KV[]) => void }) {
  const { t } = useTranslation()
  const rows = value.length ? value : []
  const set = (i: number, patch: Partial<KV>) => onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  return (
    <div className="space-y-1.5" id={id}>
      {rows.map((r, i) => (
        <div key={i} className="flex gap-1.5">
          <Input className="h-8 w-[38%] font-mono text-xs" placeholder={t('workflows.config.key')} value={r.key} onChange={(e) => set(i, { key: e.target.value })} aria-label={t('workflows.config.key')} />
          <Input className="h-8 flex-1 font-mono text-xs" placeholder={t('workflows.config.value')} value={asText(r.value)} onChange={(e) => set(i, { value: e.target.value })} aria-label={t('workflows.config.value')} />
          <Button size="icon-sm" variant="ghost" onClick={() => onChange(rows.filter((_, j) => j !== i))} aria-label={t('workflows.config.removeRow')}>
            <X />
          </Button>
        </div>
      ))}
      <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => onChange([...rows, { key: '', value: '' }])}>
        <Plus /> {t('workflows.config.addRow')}
      </Button>
    </div>
  )
}

function Field({ field, node, onParam }: { field: FieldDef; node: WfNode; onParam: (key: string, value: unknown) => void }) {
  const { t, i18n } = useTranslation()
  const platforms = usePlatforms()
  const value = node.params[field.key]
  const id = `wf-${node.id}-${field.key}`

  let control
  switch (field.kind) {
    case 'text':
      control = <Input id={id} className="h-8 font-mono text-xs" placeholder={field.placeholder} value={asText(value)} onChange={(e) => onParam(field.key, e.target.value)} />
      break
    case 'textarea':
    case 'code':
      control = (
        <textarea
          id={id}
          className={cn(textareaClass, field.kind === 'code' && 'min-h-[110px] font-mono text-xs')}
          placeholder={field.placeholder}
          value={asText(value)}
          onChange={(e) => onParam(field.key, e.target.value)}
          spellCheck={false}
        />
      )
      break
    case 'number':
      control = (
        <Input
          id={id}
          className="h-8 font-mono text-xs"
          // a placeholder like {{ trigger.n }} is allowed too, so this stays a text box
          inputMode="decimal"
          value={asText(value)}
          onChange={(e) => {
            const raw = e.target.value
            const n = Number(raw)
            onParam(field.key, raw.trim() !== '' && Number.isFinite(n) ? n : raw)
          }}
          placeholder={field.min !== undefined ? `${field.min} – ${field.max}` : undefined}
        />
      )
      break
    case 'switch':
      control = <Switch id={id} checked={value !== false} onCheckedChange={(v) => onParam(field.key, v)} />
      break
    case 'keyvalue':
      control = <KeyValueEditor id={id} value={Array.isArray(value) ? (value as KV[]) : []} onChange={(v) => onParam(field.key, v)} />
      break
    case 'select':
      control = (
        <Select value={asText(value) || NONE} onValueChange={(v) => onParam(field.key, v === NONE ? '' : v)}>
          <SelectTrigger id={id} size="sm" className="w-full text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {field.options.map((o) => (
              <SelectItem key={o || NONE} value={o || NONE} className="text-xs">
                {field.translate ? t(`workflows.options.${field.key}.${o || 'any'}` as 'workflows.options.level.info') : o}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )
      break
    case 'platform':
    case 'action': {
      const list = platforms.data?.filter((p) => p.actions.length) ?? []
      const options =
        field.kind === 'platform'
          ? list.map((p) => ({ value: p.key, label: p.label }))
          : (list.find((p) => p.key === node.params.platform)?.actions ?? []).map((a) => ({ value: a.id, label: a.labels[i18n.language] ?? a.labels.en ?? a.id }))
      control = options.length ? (
        <Select value={asText(value) || undefined} onValueChange={(v) => onParam(field.key, v)}>
          <SelectTrigger id={id} size="sm" className="w-full text-xs">
            <SelectValue placeholder={t('workflows.config.choose')} />
          </SelectTrigger>
          <SelectContent>
            {options.map((o) => (
              <SelectItem key={o.value} value={o.value} className="text-xs">
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      ) : (
        <Input id={id} className="h-8 font-mono text-xs" value={asText(value)} onChange={(e) => onParam(field.key, e.target.value)} />
      )
      break
    }
  }

  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="text-xs">
        {t(`workflows.fields.${field.key}` as 'workflows.fields.url')}
      </Label>
      {control}
    </div>
  )
}

function Variables({ nodeId, upstream }: { nodeId: string; upstream: WfNode[] }) {
  const { t } = useTranslation()
  const copy = (text: string) => copyText(text).then(() => toast.success(t('workflows.config.copied'), { description: text }))
  const refs = [
    ...upstream.map((n) => ({ ref: isTrigger(n.type) ? '{{ trigger }}' : `{{ nodes.${n.id} }}`, label: n.name || n.id })),
    { ref: '{{ now }}', label: t('workflows.config.now') },
  ]
  return (
    <div className="space-y-1.5 rounded-xl border border-dashed p-2.5" data-node={nodeId}>
      <div className="flex items-center gap-1.5 text-xs font-medium">
        <Braces className="size-3.5 text-muted-foreground" /> {t('workflows.config.variables')}
      </div>
      <p className="text-[11px] leading-snug text-muted-foreground">{t('workflows.config.variablesHint', { ref: '{{ nodes.http_1.body.id }}' })}</p>
      <div className="flex flex-wrap gap-1">
        {refs.map((r) => (
          <button
            key={r.ref}
            type="button"
            onClick={() => void copy(r.ref)}
            title={r.label}
            className="inline-flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 font-mono text-[11px] hover:bg-muted/70"
          >
            {r.ref} <Copy className="size-3 text-muted-foreground" />
          </button>
        ))}
      </div>
    </div>
  )
}

export function NodeConfig({
  node,
  upstream,
  report,
  webhook,
  onChange,
  onDelete,
}: {
  node: WfNode
  upstream: WfNode[]
  report?: NodeReport
  webhook?: string | null
  onChange: (patch: Partial<WfNode>) => void
  onDelete: () => void
}) {
  const { t } = useTranslation()
  const def = nodeDef(node.type)
  const trigger = isTrigger(node.type)
  const onParam = (key: string, value: unknown) => onChange({ params: { ...node.params, [key]: value } })
  const fields = (def?.fields ?? []).filter((f) => !def?.showIf?.[f.key] || def.showIf[f.key](node.params))
  const label = def ? t(`workflows.nodes.${def.key}.label` as 'workflows.nodes.log.label') : node.type

  return (
    <div className="space-y-4">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <div className="text-sm font-semibold">{label}</div>
          {def && <p className="text-xs text-muted-foreground">{t(`workflows.nodes.${def.key}.desc` as 'workflows.nodes.log.desc')}</p>}
        </div>
        <Button size="icon-sm" variant="ghost" className="text-destructive hover:bg-destructive/10 hover:text-destructive" onClick={onDelete} aria-label={t('workflows.config.deleteNode')}>
          <Trash2 />
        </Button>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor={`wf-${node.id}-name`} className="text-xs">
          {t('workflows.config.name')}
        </Label>
        <Input id={`wf-${node.id}-name`} className="h-8 text-xs" value={node.name} placeholder={label} onChange={(e) => onChange({ name: e.target.value })} maxLength={100} />
        <div className="font-mono text-[11px] text-muted-foreground">id: {node.id}</div>
      </div>

      {node.type === 'trigger.webhook' && (
        <div className="space-y-1.5 rounded-xl bg-muted/50 p-2.5 text-xs">
          <div className="font-medium">{t('workflows.config.webhookUrl')}</div>
          {webhook ? (
            <button type="button" className="flex w-full items-center gap-1.5 text-left font-mono text-[11px] break-all hover:text-primary" onClick={() => void copyText(webhook).then(() => toast.success(t('workflows.config.copied')))}>
              <span className="min-w-0 flex-1">POST {webhook}</span>
              <Copy className="size-3.5 shrink-0" />
            </button>
          ) : (
            <p className="text-muted-foreground">{t('workflows.config.webhookAfterSave')}</p>
          )}
          <p className="text-muted-foreground">{t('workflows.config.webhookHint', { ref: '{{ trigger.body }}' })}</p>
        </div>
      )}
      {node.type === 'trigger.manual' && <p className="text-xs text-muted-foreground">{t('workflows.config.manualHint', { ref: '{{ trigger }}' })}</p>}

      {fields.map((f) => (
        <Field key={f.key} field={f} node={node} onParam={onParam} />
      ))}

      {!trigger && (
        <div className="space-y-1.5">
          <Label className="text-xs" htmlFor={`wf-${node.id}-onerror`}>
            {t('workflows.config.onError')}
          </Label>
          <Select value={node.onError ?? 'stop'} onValueChange={(v) => onChange({ onError: v as OnError })}>
            <SelectTrigger id={`wf-${node.id}-onerror`} size="sm" className="w-full text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {(['stop', 'continue', 'branch'] as const).map((o) => (
                <SelectItem key={o} value={o} className="text-xs">
                  {t(`workflows.onError.${o}`)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )}

      {!trigger && <Variables nodeId={node.id} upstream={upstream} />}

      {report && (
        <div className="space-y-1.5">
          <div className="text-xs font-medium">{t('workflows.config.lastOutput')}</div>
          {report.error && <div className="rounded-lg bg-destructive/10 p-2 text-xs break-words text-destructive">{report.error}</div>}
          {report.output !== undefined && (
            <pre className="max-h-64 overflow-auto rounded-lg bg-muted/60 p-2 font-mono text-[11px] leading-relaxed break-all whitespace-pre-wrap">
              {JSON.stringify(report.output, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}
