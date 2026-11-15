import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Ban, Download, Percent, TrendingUp, UserPlus, Wallet } from 'lucide-react'
import { toast } from 'sonner'
import { describeError } from '@/core/i18n/errors'
import { PageHeader } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { BarList, ColumnChart, compactMoney, dayLabel, FilterTabs, isoDate, money, num, SectionCard, shopApi, shopKeys, StatCard } from '@/modules/shop'
import { cn } from '@/shared/lib/utils'

const PRESETS = { d7: 7, d30: 30, d90: 90, y1: 365 } as const
type Preset = keyof typeof PRESETS | ''

const range = (days: number) => ({ from: isoDate(new Date(Date.now() - (days - 1) * 86400e3)), to: isoDate(new Date()) })

export default function ShopReports() {
  const { t } = useTranslation()
  const [preset, setPreset] = useState<Preset>('d30')
  const [{ from, to }, setRange] = useState(range(30))
  const valid = !!from && !!to && from <= to
  const { data: r, isPending } = useQuery({
    queryKey: [...shopKeys.reports, from, to],
    queryFn: () => shopApi.reportSummary(from, to),
    enabled: valid,
    placeholderData: keepPreviousData,
  })
  const csv = (kind: 'orders' | 'transactions') => shopApi.reportCsv(kind, from, to).catch((e: unknown) => toast.error(t('common.error'), { description: describeError(e) }))
  const txLabel = (k: string) => t(`shop.txType.${k}` as 'shop.txType.topup', { defaultValue: k })
  const days = r?.days ?? []

  return (
    <>
      <PageHeader
        title={t('shopReports.title')}
        description={t('shopReports.subtitle')}
        actions={
          <>
            <Button variant="outline" disabled={!valid} onClick={() => csv('orders')}>
              <Download /> {t('shop.reports.csvOrders')}
            </Button>
            <Button variant="outline" disabled={!valid} onClick={() => csv('transactions')}>
              <Download /> {t('shop.reports.csvLedger')}
            </Button>
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <FilterTabs<Preset>
          value={preset}
          onChange={(v) => {
            if (!v) return
            setPreset(v)
            setRange(range(PRESETS[v]))
          }}
          options={(Object.keys(PRESETS) as (keyof typeof PRESETS)[]).map((k) => ({ value: k, label: t(`shop.reports.presets.${k}`) }))}
        />
        <div className="flex w-full items-center gap-2 sm:w-auto">
          <Input
            type="date"
            aria-label={t('shop.reports.from')}
            className="min-w-0 flex-1 sm:w-40 sm:flex-none"
            value={from}
            max={to}
            onChange={(e) => {
              setPreset('')
              setRange({ from: e.target.value, to })
            }}
          />
          <span className="text-muted-foreground">→</span>
          <Input
            type="date"
            aria-label={t('shop.reports.to')}
            className="min-w-0 flex-1 sm:w-40 sm:flex-none"
            value={to}
            min={from}
            onChange={(e) => {
              setPreset('')
              setRange({ from, to: e.target.value })
            }}
          />
        </div>
      </div>

      <div className={cn('grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5', !isPending && !r && 'opacity-60')}>
        <StatCard
          loading={isPending}
          label={t('shop.reports.revenue')}
          value={money(r?.revenue)}
          hint={r && t('shop.reports.revenueHint', { orders: num(r.orders), aov: money(r.aov) })}
          icon={TrendingUp}
          className="sm:col-span-2 xl:col-span-1"
        />
        <StatCard loading={isPending} label={t('shop.reports.topup')} value={money(r?.topup)} icon={Wallet} tone="bg-success" />
        <StatCard loading={isPending} label={t('shop.reports.discount')} value={money(r?.discount)} icon={Percent} tone="bg-warning" />
        <StatCard loading={isPending} label={t('shop.reports.newUsers')} value={num(r?.new_users)} icon={UserPlus} tone="bg-info" />
        <StatCard loading={isPending} label={t('shop.reports.cancelled')} value={num(r?.cancelled)} icon={Ban} tone="bg-destructive" />
      </div>

      <SectionCard title={t('shop.reports.revenueByDay')} className="mt-4" bodyClassName="p-4">
        {!r ? (
          <Skeleton className="h-56 w-full rounded-xl" />
        ) : (
          <ColumnChart
            label={t('shop.reports.revenueByDay')}
            format={compactMoney}
            height={220}
            data={days.map((d) => ({ label: dayLabel(d.day), value: d.revenue, tip: t('shop.overview.tip', { day: dayLabel(d.day), orders: d.orders }) }))}
          />
        )}
      </SectionCard>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <SectionCard title={t('shop.reports.topupByDay')} bodyClassName="p-4">
          {!r ? <Skeleton className="h-44 w-full rounded-xl" /> : <ColumnChart label={t('shop.reports.topupByDay')} format={compactMoney} data={days.map((d) => ({ label: dayLabel(d.day), value: d.topup }))} />}
        </SectionCard>
        <SectionCard title={t('shop.reports.usersByDay')} bodyClassName="p-4">
          {!r ? (
            <Skeleton className="h-44 w-full rounded-xl" />
          ) : (
            <ColumnChart label={t('shop.reports.usersByDay')} format={(n) => num(Math.round(n))} data={days.map((d) => ({ label: dayLabel(d.day), value: d.new_users }))} />
          )}
        </SectionCard>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <SectionCard title={t('shop.reports.topProducts')} bodyClassName="p-4">
          {r?.top_products.length ? (
            <BarList
              format={compactMoney}
              data={r.top_products.map((p) => ({ label: p.name, value: p.revenue, tip: t('shop.reports.productTip', { name: p.name, qty: num(p.quantity), orders: num(p.orders) }) }))}
            />
          ) : (
            <p className="text-sm text-muted-foreground">{r ? t('shop.reports.empty') : '…'}</p>
          )}
        </SectionCard>
        <SectionCard title={t('shop.reports.byType')}>
          {r && Object.keys(r.by_tx_type).length ? (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-5">{t('shop.customers.type')}</TableHead>
                  <TableHead className="pr-5 text-right">{t('shop.common.total')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {Object.entries(r.by_tx_type).map(([k, v]) => (
                  <TableRow key={k}>
                    <TableCell className="pl-5">{txLabel(k)}</TableCell>
                    <TableCell className={cn('pr-5 text-right font-medium tabular-nums', v > 0 ? 'text-success' : 'text-destructive')}>
                      {v > 0 ? '+' : ''}
                      {money(v)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="p-5 text-sm text-muted-foreground">{r ? t('shop.reports.empty') : '…'}</p>
          )}
        </SectionCard>
      </div>
    </>
  )
}
