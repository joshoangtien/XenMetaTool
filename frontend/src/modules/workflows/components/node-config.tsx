import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Braces, Copy, Play, Plus, Trash2, X } from 'lucide-react'
import { copyText } from '@/core/platform'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Switch } from '@/shared/components/ui/switch'
import { cn } from '@/shared/lib/utils'
import { ValueSourceField } from '@/shared/components/value-source-field'
import { asValueSource, defaultRandom, isRandom, type Charset, type ValueSource } from '@/shared/lib/value-source'
import { useAccountsList, useMailDomains, usePlatforms } from '../hooks'
import { workflowsApi } from '../api'
import { lineTone, TONE_CLASS, valuePaths } from '../lib'
import { isTrigger, nodeDef, type FieldDef } from '../nodes'
import type { NodeReport, OnError, WfNode } from '../types'

type KV = { key: string; value: unknown }
const NONE = '__none__' // Radix Select can't hold an empty value

const textareaClass =
  'w-full min-h-[72px] rounded-[10px] border-2 border-input bg-white/60 px-3 py-2 text-sm outline-none placeholder:text-muted-foreground focus-visible:border-foreground focus-visible:ring-4 focus-visible:ring-primary/25 dark:bg-black/35 dark:focus-visible:border-primary dark:focus-visible:ring-primary/15'

const asText = (v: unknown) => (v === undefined || v === null ? '' : typeof v === 'string' ? v : JSON.stringify(v))

function KeyValueEditor({
  id,
  value,
  onChange,
  keyLabel = 'key',
  keyPlaceholder,
}: {
  id: string
  value: KV[]
  onChange: (v: KV[]) => void
  keyLabel?: 'key' | 'selector'
  keyPlaceholder?: string
}) {
  const { t } = useTranslation()
  const rows = value.length ? value : []
  const set = (i: number, patch: Partial<KV>) => onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  return (
    <div className="space-y-2" id={id}>
      {rows.map((r, i) => (
        <div key={i} className="space-y-1 rounded-lg border p-2">
          <div className="flex gap-1.5">
            <Input
              className="h-8 flex-1 font-mono text-xs"
              placeholder={keyPlaceholder ?? t(`workflows.config.${keyLabel}`)}
              value={r.key}
              onChange={(e) => set(i, { key: e.target.value })}
              aria-label={t(`workflows.config.${keyLabel}`)}
            />
            <Button size="icon-sm" variant="ghost" onClick={() => onChange(rows.filter((_, j) => j !== i))} aria-label={t('workflows.config.removeRow')}>
              <X />
            </Button>
          </div>
          <ValueSourceField compact value={r.value} onChange={(v) => set(i, { value: v })} placeholder={t('workflows.config.value')} />
        </div>
      ))}
      <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => onChange([...rows, { key: '', value: '' }])}>
        <Plus /> {t('workflows.config.addRow')}
      </Button>
    </div>
  )
}

type RandomRow = {
  key: string
  kind: string
  option?: string
  style?: string
  join?: string
  length?: number | null
  charset?: Charset | null
}

function rowToSource(r: RandomRow): ValueSource {
  return asValueSource({
    mode: 'random',
    kind: r.kind,
    option: r.option ?? '',
    style: r.style,
    join: r.join,
    length: r.length,
    charset: r.charset,
  })
}

function sourceToRow(key: string, src: ValueSource): RandomRow {
  if (isRandom(src)) {
    return {
      key,
      kind: src.kind,
      option: src.option ?? '',
      style: src.style,
      join: src.join,
      length: src.length ?? null,
      charset: src.charset,
    }
  }
  const d = defaultRandom()
  return { key, kind: d.kind, option: '', style: d.style, join: d.join, length: d.length, charset: d.charset }
}

function RandomEditor({ id, value, onChange }: { id: string; value: RandomRow[]; onChange: (v: RandomRow[]) => void }) {
  const { t } = useTranslation()
  return (
    <div className="space-y-2" id={id}>
      {value.map((r, i) => (
        <div key={i} className="space-y-1.5 rounded-lg border p-2">
          <div className="flex gap-1.5">
            <Input
              className="h-8 flex-1 font-mono text-xs"
              placeholder={t('workflows.config.key')}
              value={r.key}
              onChange={(e) => onChange(value.map((row, j) => (j === i ? { ...row, key: e.target.value } : row)))}
              aria-label={t('workflows.config.key')}
            />
            <Button size="icon-sm" variant="ghost" onClick={() => onChange(value.filter((_, j) => j !== i))} aria-label={t('workflows.config.removeRow')}>
              <X />
            </Button>
          </div>
          <ValueSourceField
            allowCustom={false}
            compact
            value={rowToSource(r)}
            onChange={(src) => onChange(value.map((row, j) => (j === i ? sourceToRow(row.key, src) : row)))}
          />
        </div>
      ))}
      <Button
        size="sm"
        variant="outline"
        className="h-7 text-xs"
        onClick={() => {
          const d = defaultRandom('email')
          onChange([...value, { key: 'email', kind: d.kind, option: '', style: d.style, join: d.join, length: d.length, charset: d.charset }])
        }}
      >
        <Plus /> {t('workflows.config.addRow')}
      </Button>
      <p className="text-[11px] leading-snug text-muted-foreground">{t('workflows.hints.random', { ref: '{{ nodes.random_1.email }}' })}</p>
    </div>
  )
}

function Field({ field, node, onParam }: { field: FieldDef; node: WfNode; onParam: (key: string, value: unknown) => void }) {
  const { t, i18n } = useTranslation()
  const platforms = usePlatforms()
  const accounts = useAccountsList(field.kind === 'account')
  const domains = useMailDomains(field.kind === 'mailDomain')
  const value = node.params[field.key]
  const id = `wf-${node.id}-${field.key}`

  // default to the first Guerrilla domain (same list as Hộp thư tạm) when the node is still empty
  useEffect(() => {
    if (field.kind !== 'mailDomain' || asText(value) || !domains.data?.length) return
    onParam(field.key, domains.data[0])
    // seed once when domains arrive; onParam identity changes every render
    // eslint-disable-next-line react-hooks/exhaustive-deps -- intentionally omit onParam
  }, [field.kind, field.key, value, domains.data])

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
      control = <Switch id={id} checked={(value ?? nodeDef(node.type)?.defaults[field.key]) === true} onCheckedChange={(v) => onParam(field.key, v)} />
      break
    case 'keyvalue':
      control = (
        <KeyValueEditor
          id={id}
          value={Array.isArray(value) ? (value as KV[]) : []}
          onChange={(v) => onParam(field.key, v)}
          keyLabel={field.keyLabel}
          keyPlaceholder={field.keyPlaceholder}
        />
      )
      break
    case 'random':
      control = <RandomEditor id={id} value={Array.isArray(value) ? (value as RandomRow[]) : []} onChange={(v) => onParam(field.key, v)} />
      break
    case 'select': {
      // an option may store something else than its name (shown/hidden → false/true)
      const index = field.values ? field.values.findIndex((v) => v === (value ?? field.values![0])) : field.options.indexOf(asText(value))
      const current = field.options[index] ?? (field.values ? field.options[0] : asText(value))
      control = (
        <Select
          value={current || NONE}
          onValueChange={(v) => {
            const option = v === NONE ? '' : v
            onParam(field.key, field.values ? field.values[field.options.indexOf(option)] : option)
          }}
        >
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
    }
    case 'account': {
      const list = accounts.data ?? []
      control = list.length ? (
        <Select value={asText(value) || undefined} onValueChange={(v) => onParam(field.key, v)}>
          <SelectTrigger id={id} size="sm" className="w-full text-xs">
            <SelectValue placeholder={t('workflows.config.choose')} />
          </SelectTrigger>
          <SelectContent>
            {list.map((a) => (
              <SelectItem key={a.id} value={a.id} className="text-xs">
                {a.email} · {a.platform}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      ) : (
        <Input id={id} className="h-8 font-mono text-xs" value={asText(value)} onChange={(e) => onParam(field.key, e.target.value)} placeholder="account id" />
      )
      break
    }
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
    case 'mailDomain': {
      const list = domains.data ?? []
      control = list.length ? (
        <Select value={asText(value) || list[0]} onValueChange={(v) => onParam(field.key, v)}>
          <SelectTrigger id={id} size="sm" className="w-full font-mono text-xs">
            <SelectValue placeholder={t('workflows.config.choose')} />
          </SelectTrigger>
          <SelectContent>
            {list.map((d) => (
              <SelectItem key={d} value={d} className="font-mono text-xs">
                {d}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      ) : (
        <Input id={id} className="h-8 font-mono text-xs" value={asText(value)} onChange={(e) => onParam(field.key, e.target.value)} placeholder="sharklasers.com" />
      )
      break
    }
    case 'valueSource':
      control = (
        <ValueSourceField
          id={id}
          compact
          value={value}
          onChange={(v) => onParam(field.key, v)}
          placeholder={'placeholder' in field ? field.placeholder : undefined}
        />
      )
      break
  }

  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="text-xs">
        {t(`workflows.fields.${field.key}` as 'workflows.fields.url')}
      </Label>
      {control}
      {HINTS.has(field.key) && <p className="text-[11px] leading-snug text-muted-foreground">{t(`workflows.hints.${field.key}` as 'workflows.hints.selector')}</p>}
    </div>
  )
}

const HINTS = new Set(['selector', 'repeat', 'headless', 'profile', 'attribute'])

function PathList({
  paths,
  onPick,
  className,
}: {
  paths: { path: string; preview: string }[]
  onPick: (ref: string) => void
  className?: string
}) {
  if (!paths.length) return null
  return (
    <div className={cn('max-h-48 space-y-0.5 overflow-auto rounded-lg border bg-muted/40 p-1', className)}>
      {paths.map((p) => {
        const ref = `{{ ${p.path} }}`
        return (
          <button
            key={p.path}
            type="button"
            className="flex w-full items-center gap-2 rounded-md px-1.5 py-1 text-left hover:bg-background"
            onClick={() => onPick(ref)}
            title={ref}
          >
            <span className="min-w-0 flex-1 truncate font-mono text-[10px]">{p.path}</span>
            <span className="max-w-[40%] shrink-0 truncate text-[10px] text-muted-foreground">{p.preview}</span>
          </button>
        )
      })}
    </div>
  )
}

function Variables({
  nodeId,
  upstream,
  upstreamReports,
}: {
  nodeId: string
  upstream: WfNode[]
  upstreamReports?: Record<string, NodeReport>
}) {
  const { t } = useTranslation()
  const copy = (text: string) => copyText(text).then(() => toast.success(t('workflows.config.copied'), { description: text }))
  const roots = [
    ...upstream.map((n) => ({
      root: isTrigger(n.type) ? 'trigger' : `nodes.${n.id}`,
      label: n.name || n.id,
      output: upstreamReports?.[n.id]?.output,
    })),
    { root: 'now', label: t('workflows.config.now'), output: undefined as unknown },
  ]
  return (
    <div className="space-y-2" data-node={nodeId}>
      <p className="text-[11px] leading-snug text-muted-foreground">{t('workflows.config.variablesHint', { ref: '{{ nodes.http_1.body.id }}' })}</p>
      <div className="flex flex-wrap gap-1">
        {roots.map((r) => (
          <button
            key={r.root}
            type="button"
            className="inline-flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 font-mono text-[11px] hover:bg-muted/70"
            onClick={() => void copy(`{{ ${r.root} }}`)}
            title={r.label}
          >
            {`{{ ${r.root} }}`} <Copy className="size-3 text-muted-foreground" />
          </button>
        ))}
      </div>
      {roots.map((r) => {
        if (r.output === undefined) return null
        const paths = valuePaths(r.output, r.root).slice(0, 60)
        if (paths.length <= 1) return null
        return (
          <div key={`paths-${r.root}`} className="space-y-1">
            <div className="text-[10px] font-medium text-muted-foreground">{r.label}</div>
            <PathList paths={paths} onPick={(ref) => void copy(ref)} className="max-h-56" />
          </div>
        )
      })}
      {!upstream.some((n) => upstreamReports?.[n.id]?.output !== undefined) && (
        <p className="text-[11px] text-muted-foreground">{t('workflows.config.variablesNeedRun')}</p>
      )}
    </div>
  )
}

const isScreenshot = (v: unknown): v is { file: string } => !!v && typeof v === 'object' && typeof (v as { file?: unknown }).file === 'string'

function Screenshot({ runId, file }: { runId: string; file: string }) {
  const { t } = useTranslation()
  const [loaded, setLoaded] = useState<{ key: string; src: string } | null>(null)
  const key = `${runId}/${file}`
  useEffect(() => {
    let url: string | null = null
    let cancelled = false
    workflowsApi
      .file(runId, file)
      .then((u) => {
        url = u
        if (cancelled) URL.revokeObjectURL(u)
        else setLoaded({ key: `${runId}/${file}`, src: u })
      })
      .catch(() => {})
    return () => {
      cancelled = true
      if (url) URL.revokeObjectURL(url)
    }
  }, [runId, file])
  const src = loaded?.key === key ? loaded.src : null
  if (!src) return <div className="h-32 animate-pulse rounded-lg bg-muted" />
  return (
    <a href={src} target="_blank" rel="noreferrer" title={t('workflows.config.openImage')}>
      <img src={src} alt={file} className="w-full rounded-lg border" />
    </a>
  )
}

export function NodeConfig({
  node,
  upstream,
  upstreamReports,
  report,
  runId,
  webhook,
  connected,
  testPending,
  onChange,
  onDelete,
  onTest,
}: {
  node: WfNode
  upstream: WfNode[]
  upstreamReports?: Record<string, NodeReport>
  report?: NodeReport
  runId?: string | null
  webhook?: string | null
  /** Reachable from the trigger — false means "test this node alone". */
  connected?: boolean
  testPending?: boolean
  onChange: (patch: Partial<WfNode>) => void
  onDelete: () => void
  onTest?: () => void
}) {
  const { t } = useTranslation()
  const def = nodeDef(node.type)
  const trigger = isTrigger(node.type)
  const onParam = (key: string, value: unknown) => onChange({ params: { ...node.params, [key]: value } })
  const fields = (def?.fields ?? []).filter((f) => !def?.showIf?.[f.key] || def.showIf[f.key](node.params))
  const label = def ? t(`workflows.nodes.${def.key}.label` as 'workflows.nodes.log.label') : node.type
  const copy = (text: string) => copyText(text).then(() => toast.success(t('workflows.config.copied'), { description: text }))
  const outRoot = isTrigger(node.type) ? 'trigger' : `nodes.${node.id}`

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      <div className="flex shrink-0 flex-wrap items-start gap-2 border-b pb-3">
        <div className="min-w-0 flex-1">
          <div className="text-base font-semibold">{label}</div>
          {def && <p className="text-xs text-muted-foreground">{t(`workflows.nodes.${def.key}.desc` as 'workflows.nodes.log.desc')}</p>}
          <div className="mt-0.5 font-mono text-[11px] text-muted-foreground">id: {node.id}</div>
        </div>
        {onTest && !trigger && (
          <Button size="sm" variant="outline" className="h-8 shrink-0 text-xs" disabled={testPending} onClick={onTest} title={connected ? t('workflows.config.testUntil') : t('workflows.config.testAlone')}>
            <Play className="size-3.5" /> {connected ? t('workflows.config.testUntil') : t('workflows.config.testAlone')}
          </Button>
        )}
        <Button size="icon-sm" variant="ghost" className="text-destructive hover:bg-destructive/10 hover:text-destructive" onClick={onDelete} aria-label={t('workflows.config.deleteNode')}>
          <Trash2 />
        </Button>
      </div>

      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-3">
        {/* INPUT — variables from upstream */}
        <section className="flex min-h-0 flex-col gap-2 overflow-hidden rounded-xl border bg-muted/20 p-3">
          <div className="flex shrink-0 items-center gap-1.5 text-xs font-semibold tracking-wide uppercase">
            <Braces className="size-3.5 text-muted-foreground" /> {t('workflows.config.colInput')}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {trigger ? (
              <p className="text-[11px] text-muted-foreground">{t('workflows.config.manualHint', { ref: '{{ trigger }}' })}</p>
            ) : (
              <Variables nodeId={node.id} upstream={upstream} upstreamReports={upstreamReports} />
            )}
          </div>
        </section>

        {/* Parameters */}
        <section className="flex min-h-0 flex-col gap-2 overflow-hidden rounded-xl border p-3">
          <div className="shrink-0 text-xs font-semibold tracking-wide uppercase">{t('workflows.config.colParams')}</div>
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
            <div className="space-y-1.5">
              <Label htmlFor={`wf-${node.id}-name`} className="text-xs">
                {t('workflows.config.name')}
              </Label>
              <Input id={`wf-${node.id}-name`} className="h-8 text-xs" value={node.name} placeholder={label} onChange={(e) => onChange({ name: e.target.value })} maxLength={100} />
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
          </div>
        </section>

        {/* OUTPUT */}
        <section className="flex min-h-0 flex-col gap-2 overflow-hidden rounded-xl border bg-muted/20 p-3">
          <div className="shrink-0 text-xs font-semibold tracking-wide uppercase">{t('workflows.config.colOutput')}</div>
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto">
            <p className="text-[11px] text-muted-foreground">{t('workflows.config.lastOutputHint')}</p>
            {!report && <p className="text-[11px] text-muted-foreground">{t('workflows.config.outputEmpty')}</p>}
            {report?.error && <div className="rounded-lg bg-destructive/10 p-2 text-xs break-words text-destructive">{report.error}</div>}
            {runId && isScreenshot(report?.output) && <Screenshot runId={runId} file={report.output.file} />}
            {report?.output !== undefined && (
              <>
                <PathList paths={valuePaths(report.output, outRoot)} onPick={(ref) => void copy(ref)} className="max-h-56" />
                <pre className="max-h-48 overflow-auto rounded-lg bg-muted/60 p-2 font-mono text-[11px] leading-relaxed break-all whitespace-pre-wrap">
                  {JSON.stringify(report.output, null, 2)}
                </pre>
              </>
            )}
            {report?.logs && report.logs.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-xs font-medium">{t('workflows.config.stepLogs')}</div>
                <div className="max-h-40 overflow-auto rounded-lg bg-muted/60 p-2 font-mono text-[11px] leading-5 dark:bg-black/30">
                  {report.logs.map((l) => (
                    <div key={l.seq} className={cn('break-all', TONE_CLASS[lineTone(l.line)])}>
                      {l.line}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  )
}
