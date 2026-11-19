import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Dices, RefreshCw } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { cn } from '@/shared/lib/utils'
import {
  asValueSource,
  customText,
  defaultRandom,
  isRandom,
  previewRandom,
  VALUE_KINDS,
  type Charset,
  type RandomSpec,
  type ValueKind,
  type ValueSource,
} from '@/shared/lib/value-source'

const CHARSET_KEYS = ['lower', 'upper', 'digits', 'special', 'icons'] as const

type Props = {
  id?: string
  value: unknown
  onChange: (v: ValueSource) => void
  placeholder?: string
  className?: string
  /** When true, only Custom | Random for a single stored value (KeyValue). When false, always RandomSpec (data.random row). */
  allowCustom?: boolean
  compact?: boolean
}

export function ValueSourceField({ id, value, onChange, placeholder, className, allowCustom = true, compact }: Props) {
  const { t } = useTranslation()
  const src = asValueSource(value)
  const random = isRandom(src) ? src : defaultRandom()
  const mode = !allowCustom ? 'random' : isRandom(src) ? 'random' : 'custom'
  const [sample, setSample] = useState('')

  const setMode = (next: 'custom' | 'random') => {
    if (next === 'custom') onChange(typeof src === 'string' ? src : customText(src) || '')
    else onChange(isRandom(src) ? src : defaultRandom())
  }

  const patchRandom = (patch: Partial<RandomSpec>) => {
    const base = isRandom(src) ? src : defaultRandom()
    onChange({ ...base, ...patch })
  }

  const setCharset = (key: (typeof CHARSET_KEYS)[number], on: boolean) => {
    const charset: Charset = { ...(random.charset ?? defaultRandom(random.kind).charset!), [key]: on }
    patchRandom({ charset })
  }

  const showCharset = mode === 'random' && (random.style === 'gibberish' || random.kind === 'password')
  const showJoin = mode === 'random' && (random.style === 'meaningful' || random.kind === 'name' || random.kind === 'text' || random.kind === 'url')
  const showOption =
    mode === 'random' && (random.kind === 'email' || random.kind === 'number' || random.kind === 'pick' || (random.kind === 'text' && random.style === 'gibberish' && !random.length))

  return (
    <div className={cn('space-y-1.5', className)} id={id}>
      {allowCustom && (
        <div className="flex gap-1">
          <Button type="button" size="sm" variant={mode === 'custom' ? 'default' : 'outline'} className="h-7 flex-1 text-xs" onClick={() => setMode('custom')}>
            {t('common.valueSource.custom')}
          </Button>
          <Button type="button" size="sm" variant={mode === 'random' ? 'default' : 'outline'} className="h-7 flex-1 text-xs" onClick={() => setMode('random')}>
            <Dices className="size-3.5" /> {t('common.valueSource.random')}
          </Button>
        </div>
      )}

      {mode === 'custom' ? (
        <Input
          className={cn('font-mono text-xs', compact ? 'h-8' : 'h-8')}
          value={customText(src)}
          placeholder={placeholder}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : (
        <div className="space-y-1.5 rounded-lg border p-2">
          <div className="flex flex-wrap gap-1.5">
            <Select value={random.kind} onValueChange={(kind) => patchRandom({ ...defaultRandom(kind as ValueKind), kind: kind as ValueKind })}>
              <SelectTrigger size="sm" className="h-8 min-w-[120px] flex-1 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {VALUE_KINDS.map((k) => (
                  <SelectItem key={k} value={k} className="text-xs">
                    {t(`common.valueSource.kind.${k}`)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={random.style} onValueChange={(style) => patchRandom({ style: style as RandomSpec['style'] })}>
              <SelectTrigger size="sm" className="h-8 w-[130px] text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="meaningful" className="text-xs">
                  {t('common.valueSource.style.meaningful')}
                </SelectItem>
                <SelectItem value="gibberish" className="text-xs">
                  {t('common.valueSource.style.gibberish')}
                </SelectItem>
              </SelectContent>
            </Select>
            {showJoin && (
              <Select value={random.join} onValueChange={(join) => patchRandom({ join: join as RandomSpec['join'] })}>
                <SelectTrigger size="sm" className="h-8 w-[120px] text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="adjacent" className="text-xs">
                    {t('common.valueSource.join.adjacent')}
                  </SelectItem>
                  <SelectItem value="spaced" className="text-xs">
                    {t('common.valueSource.join.spaced')}
                  </SelectItem>
                </SelectContent>
              </Select>
            )}
          </div>

          {(random.kind === 'password' || random.kind === 'text' || random.kind === 'username') && (
            <Input
              className="h-8 font-mono text-xs"
              inputMode="numeric"
              placeholder={t('common.valueSource.length')}
              value={random.length ?? ''}
              onChange={(e) => {
                const n = Number(e.target.value)
                patchRandom({ length: e.target.value.trim() && Number.isFinite(n) ? n : null })
              }}
            />
          )}

          {showOption && (
            <Input
              className="h-8 font-mono text-xs"
              value={random.option ?? ''}
              onChange={(e) => patchRandom({ option: e.target.value })}
              placeholder={t(`common.valueSource.option.${random.kind}` as 'common.valueSource.option.email')}
            />
          )}

          {showCharset && (
            <div className="flex flex-wrap gap-x-3 gap-y-1">
              {CHARSET_KEYS.map((key) => (
                <label key={key} className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <Checkbox
                    checked={!!(random.charset ?? defaultRandom(random.kind).charset)?.[key]}
                    onCheckedChange={(v) => setCharset(key, v === true)}
                  />
                  {t(`common.valueSource.charset.${key}`)}
                </label>
              ))}
            </div>
          )}

          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="h-7 text-xs"
              onClick={() => setSample(previewRandom(isRandom(src) ? src : random))}
            >
              <RefreshCw className="size-3.5" /> {t('common.valueSource.preview')}
            </Button>
            {sample && (
              <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-muted-foreground" title={sample}>
                {sample}
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

/** Compact dice toggle for embedding next to a key — used when parent already has layout. */
export function ValueSourceLabel({ children }: { children?: React.ReactNode }) {
  return <Label className="text-xs">{children}</Label>
}
