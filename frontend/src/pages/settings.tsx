import { useEffect, useState, type ReactNode } from 'react'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Check, Palette, Save, SlidersHorizontal, WifiOff } from 'lucide-react'
import { api } from '@/lib/api'
import { languages } from '@/i18n'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Separator } from '@/components/ui/separator'
import { EmptyState, item, LangCode, PageHeader } from '@/components/app/shared'
import { ThemeSwitcher } from '@/components/app/theme-switcher'

const MotionCard = motion.create(Card)
type Settings = Record<string, string>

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
  const [settings, setSettings] = useState<Settings | null>(null)
  const [offline, setOffline] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    api<Settings>('/settings').then(setSettings).catch(() => setOffline(true))
  }, [])

  const set = (key: string, value: string) => setSettings((s) => ({ ...s, [key]: value }))

  const save = async () => {
    setSaving(true)
    try {
      await api('/settings', { method: 'PUT', body: JSON.stringify(settings) })
      toast.success(t('settings.saved'))
      setSaved(true)
      setTimeout(() => setSaved(false), 1600)
    } catch (e) {
      toast.error(t('common.error'), { description: String(e) })
    } finally {
      setSaving(false)
    }
  }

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
                    value={settings?.concurrency ?? ''}
                    onChange={(e) => set('concurrency', e.target.value)}
                  />
                </Row>
                <Separator />
                <Row id="proxy" label={t('settings.proxy')} hint={t('settings.proxyHint')}>
                  <Input
                    id="proxy"
                    className="rounded-xl font-mono text-xs"
                    placeholder="http://user:pass@host:port"
                    value={settings?.proxy ?? ''}
                    onChange={(e) => set('proxy', e.target.value)}
                  />
                </Row>
                <Separator />
                <Row id="log_level" label={t('settings.logLevel')} hint={t('settings.logLevelHint')}>
                  <Select value={settings?.log_level ?? 'INFO'} onValueChange={(v) => set('log_level', v)}>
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
              </>
            )}
          </CardContent>
        </MotionCard>

        <motion.div variants={item} className="flex justify-end">
          <Button onClick={save} disabled={!settings || saving} className="rounded-xl shadow-md shadow-primary/25">
            {saved ? <Check /> : <Save />}
            {t('settings.save')}
          </Button>
        </motion.div>
      </div>
    </div>
  )
}
