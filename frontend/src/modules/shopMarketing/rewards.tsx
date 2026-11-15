import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Flame } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Switch } from '@/shared/components/ui/switch'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { compactMoney, Field, MiniStat, money, num, SectionCard, SettingRow, shopApi, shopKeys, useShopMutation, type CheckinConfig, type ReferralConfig, type Rewards as RewardsData } from '@/modules/shop'

const invalidate = [shopKeys.rewards]

function Checkin({ data }: { data: RewardsData['checkin'] }) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<CheckinConfig | null>(null)
  const f = draft ?? data.config
  const set = (patch: Partial<CheckinConfig>) => setDraft({ ...f, ...patch })
  const save = useShopMutation(shopApi.saveCheckin, { invalidate, success: t('shop.common.saved'), onSuccess: () => setDraft(null) })
  const preview = Array.from({ length: Math.min(Math.max(1, f.max_streak || 1), 10) }, (_, i) => f.base + f.step * i)

  return (
    <SectionCard
      title={t('shop.marketing.checkin')}
      actions={
        <Button size="sm" disabled={!draft || save.isPending} onClick={() => save.mutate(f)}>
          {t('shop.common.save')}
        </Button>
      }
      bodyClassName="grid gap-4 p-4"
    >
      <div className="divide-y rounded-xl border px-4">
        <SettingRow title={t('shop.marketing.checkinEnabled')} control={<Switch checked={f.enabled} onCheckedChange={(v) => set({ enabled: v })} />} />
        <SettingRow title={t('shop.marketing.requireDeposit')} control={<Switch checked={f.require_deposit} onCheckedChange={(v) => set({ require_deposit: v })} />} />
      </div>
      <div className="grid items-end gap-4 sm:grid-cols-3">
        <Field label={t('shop.marketing.base')}>
          <Input type="number" min={0} step={100} value={f.base} onChange={(e) => set({ base: Number(e.target.value) })} />
        </Field>
        <Field label={t('shop.marketing.step')}>
          <Input type="number" min={0} step={50} value={f.step} onChange={(e) => set({ step: Number(e.target.value) })} />
        </Field>
        <Field label={t('shop.marketing.maxStreak')}>
          <Input type="number" min={1} max={365} value={f.max_streak} onChange={(e) => set({ max_streak: Number(e.target.value) })} />
        </Field>
      </div>
      <div>
        <div className="mb-2 text-sm font-medium">{t('shop.marketing.streakPreview')}</div>
        <div className="flex flex-wrap gap-1.5">
          {preview.map((v, i) => (
            <span key={i} className="rounded-lg border bg-muted/40 px-2 py-1 text-xs tabular-nums">
              {t('shop.marketing.dayN', { n: i + 1 })}: {money(v)}
            </span>
          ))}
        </div>
      </div>
    </SectionCard>
  )
}

function Referral({ data }: { data: RewardsData['referral'] }) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<ReferralConfig | null>(null)
  const f = draft ?? data.config
  const set = (patch: Partial<ReferralConfig>) => setDraft({ ...f, ...patch })
  const save = useShopMutation(shopApi.saveReferral, { invalidate, success: t('shop.common.saved'), onSuccess: () => setDraft(null) })
  const numField = (key: keyof ReferralConfig, label: string, props: { min?: number; max?: number; step?: number }) => (
    <Field label={label}>
      <Input type="number" {...props} value={f[key] as number} onChange={(e) => set({ [key]: Number(e.target.value) } as Partial<ReferralConfig>)} />
    </Field>
  )

  return (
    <SectionCard
      title={t('shop.marketing.referral')}
      actions={
        <Button size="sm" disabled={!draft || save.isPending} onClick={() => save.mutate(f)}>
          {t('shop.common.save')}
        </Button>
      }
      bodyClassName="grid gap-4 p-4"
    >
      <div className="rounded-xl border px-4">
        <SettingRow title={t('shop.marketing.referralEnabled')} control={<Switch checked={f.enabled} onCheckedChange={(v) => set({ enabled: v })} />} />
      </div>
      <div className="grid items-end gap-4 sm:grid-cols-2">
        {numField('percent', t('shop.marketing.commission'), { min: 0, max: 50 })}
        <Field label={t('shop.marketing.basis')}>
          <Select value={f.basis} onValueChange={(v) => set({ basis: v as ReferralConfig['basis'] })}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="purchase">{t('shop.marketing.basisPurchase')}</SelectItem>
              <SelectItem value="topup">{t('shop.marketing.basisTopup')}</SelectItem>
            </SelectContent>
          </Select>
        </Field>
        {numField('window_days', t('shop.marketing.windowDays'), { min: 0, max: 3650 })}
        {numField('min_amount', t('shop.marketing.minAmount'), { min: 0, step: 1000 })}
        {numField('welcome_percent', t('shop.marketing.welcomePercent'), { min: 0, max: 50 })}
        {numField('welcome_days', t('shop.marketing.welcomeDays'), { min: 1, max: 365 })}
      </div>
      <p className="text-xs text-muted-foreground">{t('shop.marketing.referralHint')}</p>
    </SectionCard>
  )
}

export function Rewards() {
  const { t } = useTranslation()
  const { data } = useQuery({ queryKey: shopKeys.rewards, queryFn: shopApi.rewards })
  if (!data) return <Skeleton className="h-96 w-full rounded-2xl" />
  const { stats } = data.checkin
  const rf = data.referral

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Checkin data={data.checkin} />
      <SectionCard title={t('shop.marketing.checkinStats')} bodyClassName="grid gap-4 p-4">
        <div className="grid grid-cols-3 gap-3">
          <MiniStat label={t('shop.marketing.today')} value={num(stats.today)} />
          <MiniStat label={t('shop.marketing.weekUsers')} value={num(stats.week_users)} />
          <MiniStat label={t('shop.marketing.weekPaid')} value={compactMoney(stats.week_paid)} />
        </div>
        <div>
          <div className="mb-2 text-sm font-medium">{t('shop.marketing.topStreaks')}</div>
          {stats.top_streaks_today.length ? (
            <ul className="divide-y rounded-xl border">
              {stats.top_streaks_today.map((s) => (
                <li key={s.user_id} className="flex items-center justify-between px-3 py-2 text-sm">
                  <span className="font-mono text-xs">{s.user_id}</span>
                  <span className="flex items-center gap-1 font-medium">
                    <Flame className="size-4 text-warning" /> {t('shop.marketing.streakDays', { count: s.streak })}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">{t('shop.marketing.noStreaks')}</p>
          )}
        </div>
      </SectionCard>
      <Referral data={rf} />
      <SectionCard title={t('shop.marketing.topReferrers')} actions={<span className="text-xs text-muted-foreground">{t('shop.marketing.referredSummary', { count: rf.referred, amount: money(rf.paid_30d) })}</span>}>
        {rf.top.length ? (
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-5">{t('shop.common.customer')}</TableHead>
                <TableHead className="text-right">{t('shop.marketing.invited')}</TableHead>
                <TableHead className="pr-5 text-right">{t('shop.marketing.earned')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rf.top.map((u) => (
                <TableRow key={u.id}>
                  <TableCell className="pl-5">
                    <div>{u.full_name || u.id}</div>
                    <div className="font-mono text-[11px] text-muted-foreground">
                      {u.id}
                      {u.username ? ` @${u.username}` : ''}
                    </div>
                  </TableCell>
                  <TableCell className="text-right font-medium tabular-nums">{num(u.referrals)}</TableCell>
                  <TableCell className="pr-5 text-right tabular-nums">{money(u.earned)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <p className="p-5 text-sm text-muted-foreground">{t('shop.marketing.noReferrers')}</p>
        )}
      </SectionCard>
    </div>
  )
}
