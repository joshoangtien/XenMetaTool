import { useState, type FormEvent, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { BadgeCheck, KeyRound, Laptop, Loader2, LogOut, MailWarning, Send, ShieldCheck, Sparkles, UserRound } from 'lucide-react'
import { session, useMe } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { dateTime, relativeTime } from '@/shared/lib/format'
import { useNow } from '@/shared/hooks/use-now'
import { item, PageHeader, PasswordInput, PlanBadge } from '@/shared/components'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Separator } from '@/shared/components/ui/separator'
import { TelegramLinkPanel } from '@/modules/shop'
import { describeAgent, profileApi } from './api'

const MotionCard = motion.create(Card)

function Section({ icon: Icon, title, hint, children }: { icon: typeof KeyRound; title: string; hint: string; children: ReactNode }) {
  return (
    <MotionCard variants={item} className="rounded-2xl shadow-soft">
      <CardHeader className="flex flex-row items-center gap-3">
        <div className="grid size-9 place-items-center rounded-xl bg-primary/10 text-primary">
          <Icon className="size-4" />
        </div>
        <div>
          <CardTitle className="text-sm">{title}</CardTitle>
          <CardDescription className="text-xs">{hint}</CardDescription>
        </div>
      </CardHeader>
      <Separator />
      <CardContent className="pt-0">{children}</CardContent>
    </MotionCard>
  )
}

const onError = (e: unknown) => toast.error(describeError(e))

function ProfileSection() {
  const { t } = useTranslation()
  const me = useMe()!
  const [name, setName] = useState(me.name)
  const save = useMutation({
    mutationFn: () => profileApi.update(name),
    onSuccess: () => {
      toast.success(t('profile.saved'))
      void session.reloadUser()
    },
    onError,
  })
  const resend = useMutation({ mutationFn: profileApi.resendVerification, onSuccess: () => toast.success(t('profile.resent')), onError })

  return (
    <Section icon={UserRound} title={t('profile.info')} hint={t('profile.infoHint')}>
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          save.mutate()
        }}
      >
        <div className="grid gap-2">
          <Label htmlFor="name">{t('profile.name')}</Label>
          <div className="flex gap-2">
            <Input id="name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} className="rounded-xl" />
            <Button type="submit" variant="outline" disabled={save.isPending || name === me.name}>
              {t('profile.save')}
            </Button>
          </div>
        </div>
        <div className="grid gap-2">
          <Label>{t('profile.email')}</Label>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">{me.email}</span>
            {me.email_verified ? (
              <Badge variant="outline" className="gap-1 border-success/25 bg-success/10 text-success">
                <BadgeCheck /> {t('profile.verified')}
              </Badge>
            ) : (
              <>
                <Badge variant="outline" className="gap-1 border-warning/25 bg-warning/10 text-warning">
                  <MailWarning /> {t('profile.unverified')}
                </Badge>
                <Button type="button" size="sm" variant="ghost" disabled={resend.isPending} onClick={() => resend.mutate()}>
                  {t('profile.resend')}
                </Button>
              </>
            )}
          </div>
        </div>
        <div className="grid gap-2">
          <Label>{t('profile.roles')}</Label>
          <div className="flex flex-wrap gap-1.5">
            {me.roles.map((r) => (
              <Badge key={r} variant="secondary" className="font-mono text-[11px]">
                {r}
              </Badge>
            ))}
          </div>
        </div>
      </form>
    </Section>
  )
}

function PlanSection() {
  const { t, i18n } = useTranslation()
  const me = useMe()!
  const [key, setKey] = useState('')
  const redeem = useMutation({
    mutationFn: () => profileApi.redeem(key),
    onSuccess: (r) => {
      setKey('')
      toast.success(t('profile.redeemed', { plan: t(`plans.${r.plan}` as 'plans.pro') }))
      void session.reloadUser()
    },
    onError,
  })
  const { plan } = me
  const planLabel = (id: string) => (i18n.exists(`plans.${id}`) ? t(`plans.${id}` as 'plans.pro') : id)

  return (
    <Section icon={Sparkles} title={t('profile.plan')} hint={t('profile.planHint')}>
      <div className="grid gap-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-muted/30 p-4">
          <div>
            <div className="text-xs text-muted-foreground">{t('profile.current')}</div>
            <div className="mt-1 flex items-center gap-2">
              <PlanBadge plan={plan.id} label={planLabel(plan.id)} className="text-xs" />
              <span className="text-xs text-muted-foreground">
                {plan.id === 'free' ? '' : plan.expires_at ? t('profile.expires', { date: dateTime(plan.expires_at, i18n.language) }) : t('profile.lifetime')}
              </span>
            </div>
          </div>
          <div className="grid gap-1 text-right text-xs">
            {Object.entries(plan.limits).map(([k, v]) => (
              <div key={k} className="text-muted-foreground">
                {i18n.exists(`profile.limit.${k}`) ? t(`profile.limit.${k}` as 'profile.limit.bulk_actions') : k}:{' '}
                <span className="font-medium text-foreground tabular-nums">{v ?? t('profile.unlimited')}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {plan.features.length === 0 ? (
            <span className="text-xs text-muted-foreground">{t('profile.noFeatures')}</span>
          ) : (
            plan.features.map((f) => {
              const k = `profile.feature.${f.replace('.', '_')}`
              return (
                <Badge key={f} variant="outline" className="border-primary/25 bg-primary/10 text-primary">
                  {i18n.exists(k) ? t(k as 'profile.feature.accounts_bulk') : f}
                </Badge>
              )
            })
          )}
        </div>
        <form
          className="grid gap-2"
          onSubmit={(e: FormEvent) => {
            e.preventDefault()
            redeem.mutate()
          }}
        >
          <Label htmlFor="license-key">{t('profile.key')}</Label>
          <div className="flex gap-2">
            <Input
              id="license-key"
              value={key}
              onChange={(e) => setKey(e.target.value.toUpperCase())}
              placeholder={t('profile.keyPlaceholder')}
              autoComplete="off"
              spellCheck={false}
              maxLength={64}
              className="rounded-xl font-mono tracking-wider"
            />
            <Button type="submit" disabled={redeem.isPending || key.replace(/[^A-Z0-9]/g, '').length < 20}>
              {redeem.isPending ? <Loader2 className="animate-spin" /> : <KeyRound />} {t('profile.redeem')}
            </Button>
          </div>
        </form>
      </div>
    </Section>
  )
}

function SecuritySection() {
  const { t } = useTranslation()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const qc = useQueryClient()
  const change = useMutation({
    mutationFn: () => profileApi.changePassword(current, next),
    onSuccess: () => {
      setCurrent('')
      setNext('')
      toast.success(t('profile.passwordChanged'))
      void qc.invalidateQueries({ queryKey: ['profile', 'sessions'] })
    },
    onError,
  })
  const pw = { className: 'rounded-xl', showLabel: t('auth.show'), hideLabel: t('auth.hide') }
  return (
    <Section icon={ShieldCheck} title={t('profile.security')} hint={t('profile.securityHint')}>
      <form
        className="grid gap-4 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault()
          change.mutate()
        }}
      >
        <div className="grid gap-2">
          <Label htmlFor="current-password">{t('profile.currentPassword')}</Label>
          <PasswordInput id="current-password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} {...pw} />
        </div>
        <div className="grid gap-2">
          <Label htmlFor="new-password">{t('profile.newPassword')}</Label>
          <PasswordInput id="new-password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} {...pw} />
        </div>
        <p className="text-xs text-muted-foreground sm:col-span-2">{t('auth.passwordHint')}</p>
        <div className="sm:col-span-2">
          <Button type="submit" variant="outline" disabled={change.isPending || !current || next.length < 10}>
            {t('profile.changePassword')}
          </Button>
        </div>
      </form>
    </Section>
  )
}

function SessionsSection() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const now = useNow()
  const { data = [] } = useQuery({ queryKey: ['profile', 'sessions'], queryFn: profileApi.sessions })
  const refresh = () => qc.invalidateQueries({ queryKey: ['profile', 'sessions'] })
  const revoke = useMutation({ mutationFn: profileApi.revoke, onSuccess: refresh, onError })
  const revokeOthers = useMutation({
    mutationFn: profileApi.revokeOthers,
    onSuccess: (r) => {
      toast.success(t('profile.revoked', { count: r.revoked }))
      void refresh()
    },
    onError,
  })

  return (
    <Section icon={Laptop} title={t('profile.sessions')} hint={t('profile.sessionsHint')}>
      <ul className="divide-y">
        {data.map((s) => (
          <li key={s.id} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
            <Laptop className="size-4 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 truncate text-sm font-medium">
                {describeAgent(s.user_agent) ?? t('profile.unknownDevice')}
                {s.current && (
                  <Badge variant="outline" className="border-success/25 bg-success/10 text-[10px] text-success">
                    {t('profile.thisDevice')}
                  </Badge>
                )}
              </div>
              <div className="text-xs text-muted-foreground" title={dateTime(s.created_at, i18n.language)}>
                {s.ip} · {t('profile.lastActive', { time: relativeTime(s.last_used_at, i18n.language, now) ?? t('accounts.justNow') })}
              </div>
            </div>
            {!s.current && (
              <Button size="sm" variant="ghost" className="text-muted-foreground" onClick={() => revoke.mutate(s.id)}>
                <LogOut /> {t('profile.revoke')}
              </Button>
            )}
          </li>
        ))}
      </ul>
      {data.length > 1 && (
        <Button variant="outline" size="sm" className="mt-4" onClick={() => revokeOthers.mutate()} disabled={revokeOthers.isPending}>
          {t('profile.revokeOthers')}
        </Button>
      )}
    </Section>
  )
}

export default function ProfilePage() {
  const { t } = useTranslation()
  return (
    <div className="mx-auto w-full max-w-3xl">
      <PageHeader title={t('profile.title')} description={t('profile.subtitle')} />
      <div className="space-y-4">
        <ProfileSection />
        <PlanSection />
        <TelegramLinkPanel wrap={(c) => <Section icon={Send} title={t('shop.link.title')} hint={t('shop.link.hint')}>{c}</Section>} />
        <SecuritySection />
        <SessionsSection />
      </div>
    </div>
  )
}
