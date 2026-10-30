import { useTranslation } from 'react-i18next'
import { Globe, RefreshCw } from 'lucide-react'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Switch } from '@/shared/components/ui/switch'

function Card({ icon: Icon, title, children }: { icon: typeof Globe; title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3 rounded-2xl border bg-card p-5 shadow-soft">
      <span className="flex items-center gap-2 text-[11px] font-medium tracking-[0.15em] text-muted-foreground uppercase">
        <Icon className="size-3.5" /> {title}
      </span>
      {children}
    </div>
  )
}

export function DomainCard({ domains, value, disabled, onChange }: { domains: string[]; value: string; disabled?: boolean; onChange: (d: string) => void }) {
  const { t } = useTranslation()
  return (
    <Card icon={Globe} title={t('mail.domain')}>
      <Select value={value} onValueChange={onChange} disabled={disabled || !domains.length}>
        <SelectTrigger className="h-11 w-full rounded-xl font-mono text-sm" aria-label={t('mail.domain')}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {domains.map((d) => (
            <SelectItem key={d} value={d} className="font-mono">
              {d}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </Card>
  )
}

const AUTO_INTERVALS = [10, 30, 60]

export function AutoCard({ enabled, seconds, onEnabled, onSeconds }: { enabled: boolean; seconds: number; onEnabled: (v: boolean) => void; onSeconds: (s: number) => void }) {
  const { t } = useTranslation()
  return (
    <Card icon={RefreshCw} title={t('mail.auto')}>
      <div className="flex items-center gap-3">
        <Switch checked={enabled} onCheckedChange={onEnabled} aria-label={t('mail.auto')} />
        <Select value={String(seconds)} onValueChange={(v) => onSeconds(Number(v))}>
          <SelectTrigger className="h-11 flex-1 rounded-xl" aria-label={t('mail.auto')}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {AUTO_INTERVALS.map((s) => (
              <SelectItem key={s} value={String(s)}>
                {t('mail.every', { s })}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
    </Card>
  )
}
