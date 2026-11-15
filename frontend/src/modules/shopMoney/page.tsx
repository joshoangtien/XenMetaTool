import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { CheckCircle2, CircleAlert, PiggyBank, RefreshCw, Wallet } from 'lucide-react'
import { toast } from 'sonner'
import { dateTime } from '@/shared/lib/format'
import { EmptyState, PageHeader } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Switch } from '@/shared/components/ui/switch'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import {
  BarList,
  ColumnChart,
  compactMoney,
  dayLabel,
  Field,
  FilterTabs,
  InvoiceStatusBadge,
  money,
  num,
  Pager,
  PaymentStatusBadge,
  SectionCard,
  SettingRow,
  shopApi,
  shopKeys,
  StatCard,
  ToneBadge,
  usePrompt,
  useShopMutation,
  type BinanceState,
} from '@/modules/shop'
import { cn } from '@/shared/lib/utils'

type Tab = 'unmatched' | 'payments' | 'ledger'
const TX_TYPES = ['topup', 'purchase', 'refund', 'referral', 'admin_adjust', 'game_cost', 'game_prize', 'event_bonus', 'warranty_refund', 'checkin'] as const
const ALL = '__all__'
const invalidate = [shopKeys.payments, shopKeys.money, shopKeys.transactions, shopKeys.customers, shopKeys.dashboard]

function Binance() {
  const { t, i18n } = useTranslation()
  const { data: st } = useQuery({ queryKey: shopKeys.binance, queryFn: shopApi.binance })
  const [draft, setDraft] = useState<{ enabled: boolean; pay_id: string; rate: number } | null>(null)
  const f = draft ?? (st && { enabled: st.enabled, pay_id: st.pay_id, rate: st.rate })
  const save = useShopMutation(shopApi.saveBinance, { invalidate: [shopKeys.binance], success: t('shop.common.saved'), onSuccess: () => setDraft(null) })
  const poll = useShopMutation(shopApi.pollBinance, {
    invalidate: [shopKeys.binance, ...invalidate],
    onSuccess: (r: BinanceState) => {
      if (r.status.last_error) toast.error(t('shop.binance.lastError', { error: r.status.last_error }))
      else toast.success(r.new ? t('shop.binance.checkNew', { count: r.new }) : t('shop.binance.checkNone'))
    },
  })
  if (!st || !f) return <Skeleton className="h-64 w-full rounded-2xl" />
  const s = st.status
  const health = !st.keys_configured ? (
    <ToneBadge tone="destructive">{t('shop.binance.missingKeys')}</ToneBadge>
  ) : !st.enabled ? (
    <ToneBadge tone="muted">{t('shop.binance.off')}</ToneBadge>
  ) : s.last_error ? (
    <ToneBadge tone="destructive">{t('shop.binance.error')}</ToneBadge>
  ) : (
    <ToneBadge tone="success">{t('shop.binance.running')}</ToneBadge>
  )
  const dirty = !!draft
  const validRate = f.rate >= 1000 && f.rate <= 1_000_000

  return (
    <SectionCard
      title={
        <span className="flex items-center gap-2">
          {t('shop.binance.title')} {health}
        </span>
      }
      actions={
        <>
          <Button variant="outline" size="sm" disabled={!st.ready || poll.isPending} onClick={() => poll.mutate()}>
            <RefreshCw className={cn(poll.isPending && 'animate-spin')} /> {t('shop.binance.check')}
          </Button>
          <Button size="sm" disabled={!dirty || !validRate || save.isPending} onClick={() => save.mutate({ ...f, pay_id: f.pay_id.trim() })}>
            {t('shop.common.save')}
          </Button>
        </>
      }
      bodyClassName="grid gap-4 p-4"
    >
      {!st.keys_configured && <p className="rounded-xl border border-warning/30 bg-warning/10 px-3 py-2 text-sm text-warning">{t('shop.binance.keysHint')}</p>}
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label={t('shop.binance.payId')}>
          <Input className="font-mono" inputMode="numeric" maxLength={20} placeholder="123456789" value={f.pay_id} onChange={(e) => setDraft({ ...f, pay_id: e.target.value })} />
        </Field>
        <Field label={t('shop.binance.rate')} hint={`1 USDT = ${money(f.rate)}`}>
          <Input type="number" min={1000} max={1_000_000} step={10} value={f.rate} aria-invalid={!validRate} onChange={(e) => setDraft({ ...f, rate: Number(e.target.value) })} />
        </Field>
        <div className="flex items-end">
          <div className="w-full rounded-xl border px-4">
            <SettingRow title={t('shop.binance.enabled')} control={<Switch checked={f.enabled} onCheckedChange={(v) => setDraft({ ...f, enabled: v })} />} />
          </div>
        </div>
      </div>
      <p className="text-xs text-muted-foreground">
        {t('shop.binance.help', { seconds: st.poll_seconds })} {s.last_ok_at && t('shop.binance.lastOk', { date: dateTime(s.last_ok_at, i18n.language) })}
      </p>
      {s.last_error && <p className="text-xs text-destructive">{t('shop.binance.lastError', { error: s.last_error })}</p>}
      <div>
        <div className="mb-2 text-sm font-medium">{t('shop.binance.invoices')}</div>
        {st.invoices.length ? (
          <div className="overflow-hidden rounded-xl border">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-3">{t('shop.common.code')}</TableHead>
                  <TableHead>{t('shop.common.customer')}</TableHead>
                  <TableHead>{t('shop.customers.type')}</TableHead>
                  <TableHead className="text-right">{t('shop.binance.usdt')}</TableHead>
                  <TableHead className="text-right">{t('shop.binance.vnd')}</TableHead>
                  <TableHead>{t('shop.common.status')}</TableHead>
                  <TableHead className="pr-3 text-right">{t('shop.common.time')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {st.invoices.map((i) => (
                  <TableRow key={i.id}>
                    <TableCell className="pl-3 font-mono text-xs">{i.code}</TableCell>
                    <TableCell className="font-mono text-xs">{i.user_id}</TableCell>
                    <TableCell>{i.purpose === 'order' ? t('shop.binance.purposeOrder') : t('shop.binance.purposeTopup')}</TableCell>
                    <TableCell className="text-right font-medium tabular-nums">
                      {i.paid_usdt && i.paid_usdt !== i.usdt ? (
                        <>
                          {i.paid_usdt} <span className="text-muted-foreground">/ {i.usdt}</span>
                        </>
                      ) : (
                        i.usdt
                      )}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{money(i.amount_vnd)}</TableCell>
                    <TableCell>
                      <InvoiceStatusBadge status={i.status} />
                    </TableCell>
                    <TableCell className="pr-3 text-right text-xs text-muted-foreground">{dateTime(i.created_at, i18n.language)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">{t('shop.binance.noInvoices')}</p>
        )}
      </div>
    </SectionCard>
  )
}

function Ledger() {
  const { t, i18n } = useTranslation()
  const [tab, setTab] = useState<Tab>('unmatched')
  const [type, setType] = useState('')
  const [page, setPage] = useState(1)
  const [prompt, promptUi] = usePrompt()
  const payments = useQuery({
    queryKey: [...shopKeys.payments, tab, page],
    queryFn: () => shopApi.payments({ status: tab === 'unmatched' ? 'pending' : '', page }),
    enabled: tab !== 'ledger',
    placeholderData: keepPreviousData,
  })
  const ledger = useQuery({ queryKey: [...shopKeys.transactions, type, page], queryFn: () => shopApi.transactions({ type, page }), enabled: tab === 'ledger', placeholderData: keepPreviousData })
  const assign = useShopMutation((b: { id: number; user: number }) => shopApi.assignPayment(b.id, b.user), { invalidate, success: t('shop.money.assigned') })
  const txLabel = (k: string) => t(`shop.txType.${k}` as 'shop.txType.topup', { defaultValue: k })

  const askAssign = async (id: number, amount: number) => {
    const v = await prompt({
      title: t('shop.money.assignTitle'),
      message: t('shop.money.assignMsg', { amount: money(amount), id }),
      fields: [{ name: 'user', label: t('shop.money.userId'), type: 'number', required: true, min: 1, placeholder: '123456789', hint: t('shop.money.userIdHint') }],
      confirmText: t('shop.money.assign'),
    })
    if (v) assign.mutate({ id, user: Number(v.user) })
  }
  const loading = tab === 'ledger' ? ledger.isPending : payments.isPending

  return (
    <SectionCard
      title={
        <FilterTabs<Tab>
          value={tab}
          onChange={(v) => {
            setTab(v)
            setPage(1)
          }}
          options={[
            { value: 'unmatched', label: t('shop.money.tabUnmatched') },
            { value: 'payments', label: t('shop.money.tabPayments') },
            { value: 'ledger', label: t('shop.money.tabLedger') },
          ]}
        />
      }
      actions={
        tab === 'ledger' && (
          <Select
            value={type || ALL}
            onValueChange={(v) => {
              setType(v === ALL ? '' : v)
              setPage(1)
            }}
          >
            <SelectTrigger className="w-48">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>{t('shop.money.allTypes')}</SelectItem>
              {TX_TYPES.map((k) => (
                <SelectItem key={k} value={k}>
                  {txLabel(k)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )
      }
    >
      {loading ? (
        <div className="space-y-3 p-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-10 w-full rounded-lg" />
          ))}
        </div>
      ) : tab === 'ledger' ? (
        !ledger.data?.items.length ? (
          <EmptyState icon={Wallet} title={t('shop.money.noLedger')} />
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-5">#</TableHead>
                  <TableHead>{t('shop.common.time')}</TableHead>
                  <TableHead>{t('shop.common.customer')}</TableHead>
                  <TableHead>{t('shop.customers.type')}</TableHead>
                  <TableHead className="text-right">{t('shop.common.amount')}</TableHead>
                  <TableHead className="text-right">{t('shop.customers.balanceAfter')}</TableHead>
                  <TableHead className="pr-5">{t('shop.common.note')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {ledger.data.items.map((tx) => (
                  <TableRow key={tx.id}>
                    <TableCell className="pl-5 font-mono text-xs text-muted-foreground">{tx.id}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{dateTime(tx.created_at, i18n.language)}</TableCell>
                    <TableCell className="font-mono text-xs">{tx.user_id}</TableCell>
                    <TableCell>{txLabel(tx.type)}</TableCell>
                    <TableCell className={cn('text-right font-medium tabular-nums', tx.amount > 0 ? 'text-success' : 'text-destructive')}>
                      {tx.amount > 0 ? '+' : ''}
                      {money(tx.amount)}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{money(tx.balance_after)}</TableCell>
                    <TableCell className="max-w-56 truncate pr-5 text-xs text-muted-foreground">{tx.note || tx.ref || ''}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pager page={ledger.data.page} pages={ledger.data.pages} onPage={setPage} />
          </>
        )
      ) : !payments.data?.items.length ? (
        <EmptyState icon={CheckCircle2} title={tab === 'unmatched' ? t('shop.money.noUnmatched') : t('shop.money.noPayments')} />
      ) : (
        <>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-5">#</TableHead>
                <TableHead>{t('shop.common.time')}</TableHead>
                <TableHead className="text-right">{t('shop.common.amount')}</TableHead>
                <TableHead>{t('shop.money.content')}</TableHead>
                <TableHead>{t('shop.money.provider')}</TableHead>
                <TableHead>{t('shop.common.customer')}</TableHead>
                <TableHead className="pr-5">{t('shop.common.status')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {payments.data.items.map((p) => (
                <TableRow key={p.id}>
                  <TableCell className="pl-5 font-mono text-xs text-muted-foreground">{p.id}</TableCell>
                  <TableCell className="text-xs text-muted-foreground">{dateTime(p.created_at, i18n.language)}</TableCell>
                  <TableCell className="text-right font-medium tabular-nums">{money(p.amount)}</TableCell>
                  <TableCell className="max-w-64 truncate text-xs" title={p.content}>
                    {p.content}
                  </TableCell>
                  <TableCell className="font-mono text-xs">{p.provider}</TableCell>
                  <TableCell>
                    {p.status === 'pending' ? (
                      <Button size="sm" variant="outline" disabled={assign.isPending} onClick={() => askAssign(p.id, p.amount)}>
                        {t('shop.money.assign')}
                      </Button>
                    ) : (
                      <span className="font-mono text-xs">{p.user_id ?? '—'}</span>
                    )}
                  </TableCell>
                  <TableCell className="pr-5">
                    <PaymentStatusBadge status={p.status} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Pager page={payments.data.page} pages={payments.data.pages} onPage={setPage} />
        </>
      )}
      {promptUi}
    </SectionCard>
  )
}

export default function ShopMoney() {
  const { t } = useTranslation()
  const { data: o, isPending } = useQuery({ queryKey: shopKeys.money, queryFn: shopApi.moneyOverview })
  const flows = Object.entries(o?.by_type_30d ?? {})
  const txLabel = (k: string) => t(`shop.txType.${k}` as 'shop.txType.topup', { defaultValue: k })
  const inflow = flows.filter(([, v]) => v > 0).map(([k, v]) => ({ label: txLabel(k), value: v })).sort((a, b) => b.value - a.value)
  const outflow = flows.filter(([, v]) => v < 0).map(([k, v]) => ({ label: txLabel(k), value: -v })).sort((a, b) => b.value - a.value)

  return (
    <>
      <PageHeader title={t('shopMoney.title')} description={t('shopMoney.subtitle')} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard loading={isPending} label={t('shop.money.held')} value={money(o?.balance_held)} hint={t('shop.money.heldHint')} icon={PiggyBank} tone="bg-warning" />
        <StatCard loading={isPending} label={t('shop.money.topup30')} value={money(o?.topup_30d)} hint={o && t('shop.money.revenue30', { amount: money(o.revenue_30d) })} icon={Wallet} tone="bg-success" />
        <StatCard
          loading={isPending}
          label={t('shop.money.unmatched')}
          value={money(o?.unmatched_amount)}
          hint={o && t('shop.money.unmatchedHint', { count: num(o.unmatched_count) })}
          icon={CircleAlert}
          tone={o?.unmatched_count ? 'bg-destructive' : 'bg-muted-foreground'}
        />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-5">
        <SectionCard title={t('shop.money.topupByDay')} className="lg:col-span-3" bodyClassName="p-4">
          {!o ? (
            <Skeleton className="h-44 w-full rounded-xl" />
          ) : (
            <ColumnChart label={t('shop.money.topupByDay')} format={compactMoney} data={o.series.map((s) => ({ label: dayLabel(s.day), value: s.topup }))} />
          )}
        </SectionCard>
        <SectionCard title={t('shop.money.inflow')} className="lg:col-span-2" bodyClassName="grid gap-6 p-4">
          {inflow.length ? <BarList data={inflow} format={compactMoney} /> : <p className="text-sm text-muted-foreground">{isPending ? '…' : t('shop.money.none')}</p>}
          <div>
            <div className="mb-3 text-sm font-medium">{t('shop.money.outflow')}</div>
            {outflow.length ? <BarList data={outflow} format={compactMoney} /> : <p className="text-sm text-muted-foreground">{isPending ? '…' : t('shop.money.none')}</p>}
          </div>
        </SectionCard>
      </div>

      <div className="mt-4 grid gap-4">
        <Ledger />
        <Binance />
      </div>
    </>
  )
}
