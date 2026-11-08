import { useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Check, Palette, Save, SlidersHorizontal, WifiOff } from 'lucide-react'
import { api } from '@/core/api'
import { useCan } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { languages } from '@/core/i18n'
import { useRealtimeEvent } from '@/core/realtime'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Separator } from '@/shared/components/ui/separator'
import { EmptyState, item, LangCode, PageHeader } from '@/shared/components'
import { ThemeSwitcher } from '@/shared/components/theme-switcher'

const MotionCard = motion.create(Card)
type Settings = Record<string, string>
const KEY = ['settings'] as const

function Row({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-3 py-4 first:pt-0 last:pb-0 sm:grid-cols-5 sm:items-center">
      <div className="sm:col-span-2">
        <Label htmlFor={id} className="text-sm font-medium">{label}</Label>
        {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
      </div>
      <div className="sm:col-span-3">{children}</div>
    </div>
  )
}

function SectionTitle({ icon: Icon, title, hint }: { icon: typeof Palette; title: string; hint: string }) {
  return (
    <CardHeader className="flex flex-row items-center gap-3">
      <div className="grid size-9 place-items-center rounded-xl bg-primary/10 text-primary">
        <Icon className="size-4" />
      </div>
      <div>
        <CardTitle className="text-sm">{title}</CardTitle>
        <CardDescription className="text-xs">{hint}</CardDescription>
      </div>
    </CardHeader>
  )
}

export default function SettingsPage() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const can = useCan()
  const canRead = can('settings.read')
  const canWrite = can('settings.write')
  const server = useQuery({ queryKey: KEY, queryFn: () => api<Settings>('/settings'), enabled: canRead })
  // local edits on top of the server values; cleared after a successful save
  const [draft, setDraft] = useState<Settings>({})
  const [saved, setSaved] = useState(false)
  const settings = server.data ? { ...server.data, ...draft } : null
  const offline = server.isError
  const dirty = Object.keys(draft).length > 0

  // another window/instance saved: refresh, keeping unsaved local edits on top
  useRealtimeEvent('settings.changed', () => void qc.invalidateQueries({ queryKey: KEY }))

  const set = (key: string, value: string) => setDraft((d) => ({ ...d, [key]: value }))

  const save = useMutation({
    mutationFn: (body: Settings) => api('/settings', { method: 'PUT', json: body }),
    onSuccess: (_, body) => {
      qc.setQueryData<Settings>(KEY, (s) => ({ ...s, ...body }))
      setDraft({})
      toast.success(t('settings.saved'))
      setSaved(true)
      setTimeout(() => setSaved(false), 1600)
    },
    onError: (e) => toast.error(t('common.error'), { description: describeError(e) }),
  })

  return (
    <div className="mx-auto w-full max-w-3xl">
      <PageHeader title={t('settings.title')} description={t('settings.subtitle')} />

      <div className="space-y-4">
        <MotionCard variants={item} className="rounded-2xl shadow-soft">
          <SectionTitle icon={Palette} title={t('settings.appearance')} hint={t('settings.appearanceHint')} />
          <Separator />
          <CardContent>
            <Row id="theme" label={t('theme.label')}>
              <ThemeSwitcher withLabels className="w-full" />
            </Row>
            <Separator />
            <Row id="language" label={t('language.label')}>
              <Select value={i18n.resolvedLanguage} onValueChange={(v) => i18n.changeLanguage(v)}>
                <SelectTrigger id="language" className="w-full rounded-xl">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {languages.map((l) => (
                    <SelectItem key={l.code} value={l.code}>
                      <LangCode code={l.code} /> {l.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Row>
          </CardContent>
        </MotionCard>

        {canRead && (
          <MotionCard variants={item} className="rounded-2xl shadow-soft">
            <SectionTitle icon={SlidersHorizontal} title={t('settings.general')} hint={t('settings.generalHint')} />
            <Separator />
            <CardContent>
              {offline ? (
                <EmptyState icon={WifiOff} title={t('settings.offline')} />
              ) : (
                <>
                  <Row id="concurrency" label={t('settings.concurrency')} hint={t('settings.concurrencyHint')}>
                    <Input
                      id="concurrency"
                      type="number"
                      min={1}
                      max={64}
                      className="rounded-xl"
                      disabled={!canWrite}
                      value={settings?.concurrency ?? ''}
                      onChange={(e) => set('concurrency', e.target.value)}
                    />
                  </Row>
                  <Separator />
                  <Row id="group_concurrency" label={t('settings.groupConcurrency')} hint={t('settings.groupConcurrencyHint')}>
                    <Input
                      id="group_concurrency"
                      type="number"
                      min={1}
                      max={64}
                      className="rounded-xl"
                      disabled={!canWrite}
                      value={settings?.group_concurrency ?? ''}
                      onChange={(e) => set('group_concurrency', e.target.value)}
                    />
                  </Row>
                  <Separator />
                  <Row id="proxy" label={t('settings.proxy')} hint={t('settings.proxyHint')}>
                    <Input
                      id="proxy"
                      className="rounded-xl font-mono text-xs"
                      placeholder="http://user:pass@host:port"
                      disabled={!canWrite}
                      value={settings?.proxy ?? ''}
                      onChange={(e) => set('proxy', e.target.value)}
                    />
                  </Row>
                  <Separator />
                  <Row id="log_level" label={t('settings.logLevel')} hint={t('settings.logLevelHint')}>
                    <Select value={settings?.log_level ?? 'INFO'} onValueChange={(v) => set('log_level', v)} disabled={!canWrite}>
                      <SelectTrigger id="log_level" className="w-full rounded-xl">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {['DEBUG', 'INFO', 'WARNING', 'ERROR'].map((l) => (
                          <SelectItem key={l} value={l}>{l}</SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </Row>
                  <Separator />
                  <Row id="registration" label={t('settings.registration')} hint={t('settings.registrationHint')}>
                    <Select value={settings?.['auth.registration'] ?? 'open'} onValueChange={(v) => set('auth.registration', v)} disabled={!canWrite}>
                      <SelectTrigger id="registration" className="w-full rounded-xl">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="open">{t('settings.registrationOpen')}</SelectItem>
                        <SelectItem value="closed">{t('settings.registrationClosed')}</SelectItem>
                      </SelectContent>
                    </Select>
                  </Row>
                  <Separator />
                  <Row id="cloakbrowser_key" label={t('settings.cloakbrowserKey')} hint={t('settings.cloakbrowserKeyHint')}>
                    <Input
                      id="cloakbrowser_key"
                      type="password"
                      autoComplete="off"
                      className="rounded-xl font-mono text-xs"
                      placeholder="cb_…"
                      disabled={!canWrite}
                      value={settings?.['workflows.cloakbrowser_key'] ?? ''}
                      onChange={(e) => set('workflows.cloakbrowser_key', e.target.value)}
                    />
                  </Row>
                </>
              )}
            </CardContent>
          </MotionCard>
        )}

        {canWrite && (
          <motion.div variants={item} className="flex justify-end">
            <Button onClick={() => save.mutate(draft)} disabled={!dirty || save.isPending} className="rounded-xl shadow-md shadow-primary/25">
              {saved ? <Check /> : <Save />}
              {t('settings.save')}
            </Button>
          </motion.div>
        )}
      </div>
    </div>
  )
}
