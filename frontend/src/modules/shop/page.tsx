import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ArrowUpRight, Boxes, CalendarDays, Inbox, PiggyBank, TrendingUp, Users, Wallet } from 'lucide-react'
import { dateTime } from '@/shared/lib/format'
import { EmptyState, PageHeader } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { shopApi } from './api'
import { BarList, ColumnChart, SectionCard, StatCard, ToneBadge } from './components'
import { compactMoney, dayLabel, money, num } from './lib'
import { OrderStatusBadge } from './status'
import { shopKeys } from './hooks'

function Delta({ cur, prev }: { cur: number; prev: number }) {
  const { t } = useTranslation()
  if (!prev) return cur ? <span className="text-success">{t('shop.overview.newPeriod')}</span> : null
  const pct = ((cur - prev) / prev) * 100
  return (
    <span className={pct >= 0 ? 'text-success' : 'text-destructive'}>
      {t('shop.overview.vsPrev', { sign: pct >= 0 ? '▲ ' : '▼ ', pct: Math.abs(pct).toFixed(1) })}
    </span>
  )
}

export default function ShopOverview() {
  const { t, i18n } = useTranslation()
  const { data: d, isPending: loading } = useQuery({ queryKey: shopKeys.dashboard, queryFn: shopApi.dashboard, refetchInterval: 60_000 })

  const todo = [
    { label: t('shop.overview.pendingOrders'), value: d?.pending_orders ?? 0, to: '/shop/orders?status=pending' },
    { label: t('shop.overview.warrantyOpen'), value: d?.warranty_open ?? 0, to: '/shop/warranty' },
    { label: t('shop.overview.unmatched'), value: d?.unmatched_payments ?? 0, to: '/shop/money' },
    { label: t('shop.overview.spinsToday'), value: d?.spins_today ?? 0, to: '/shop/marketing?tab=game' },
  ]

  return (
    <>
      <PageHeader title={t('shop.title')} description={t('shop.subtitle')} />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          loading={loading}
          label={t('shop.overview.month')}
          value={money(d?.month.revenue)}
          hint={
            d && (
              <span className="flex flex-wrap gap-x-2">
                <Delta cur={d.month.revenue} prev={d.month.prev_revenue} />
                <span>· {t('shop.overview.orders', { count: d.month.orders })}</span>
              </span>
            )
          }
          icon={TrendingUp}
          brut
        />
        <StatCard
          loading={loading}
          label={t('shop.overview.today')}
          value={money(d?.today.revenue)}
          hint={d && t('shop.overview.todayHint', { orders: num(d.today.orders), users: num(d.today.new_users) })}
          icon={CalendarDays}
          tone="bg-info"
        />
        <StatCard
          loading={loading}
          label={t('shop.overview.topupToday')}
          value={money(d?.today.topup)}
          hint={d && t('shop.overview.topupMonth', { amount: money(d.month.topup) })}
          icon={Wallet}
          tone="bg-success"
        />
        <StatCard loading={loading} label={t('shop.overview.held')} value={money(d?.balance_held)} hint={t('shop.overview.heldHint')} icon={PiggyBank} tone="bg-warning" />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <SectionCard title={t('shop.overview.revenueByDay')} actions={d && <span className="text-xs text-muted-foreground">{t('shop.overview.week', { amount: money(d.week.revenue) })}</span>} className="lg:col-span-2" bodyClassName="p-4">
          {loading || !d ? (
            <Skeleton className="h-44 w-full rounded-xl" />
          ) : (
            <ColumnChart
              label={t('shop.overview.revenueByDay')}
              format={compactMoney}
              data={d.series.map((s) => ({ label: dayLabel(s.day), value: s.revenue, tip: t('shop.overview.tip', { day: dayLabel(s.day), orders: s.orders }) }))}
            />
          )}
        </SectionCard>

        <SectionCard title={t('shop.overview.todo')} bodyClassName="p-2">
          <ul>
            {todo.map((row) => (
              <li key={row.to + row.label}>
                <Link to={row.to} className="flex items-center justify-between rounded-lg px-3 py-2.5 text-sm transition-colors hover:bg-muted">
                  <span>{row.label}</span>
                  {loading ? <Skeleton className="h-5 w-8" /> : row.value ? <ToneBadge tone="warning">{num(row.value)}</ToneBadge> : <span className="text-muted-foreground tabular-nums">0</span>}
                </Link>
              </li>
            ))}
          </ul>
          <div className="mt-1 grid grid-cols-2 gap-2 border-t px-3 pt-3 pb-1 text-xs text-muted-foreground">
            <div className="flex items-center gap-2">
              <Users className="size-3.5" /> {t('shop.overview.users')}: <b className="text-foreground tabular-nums">{num(d?.users_total)}</b>
            </div>
            <div className="flex items-center gap-2">
              <Boxes className="size-3.5" /> {t('shop.overview.stock')}: <b className="text-foreground tabular-nums">{num(d?.stock_total)}</b>
            </div>
          </div>
        </SectionCard>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <SectionCard title={t('shop.overview.topProducts')} bodyClassName="p-4">
          {d && d.top_products.length ? (
            <BarList format={compactMoney} data={d.top_products.map((p) => ({ label: p.name, value: p.revenue, tip: `${p.name} · ${p.quantity}` }))} />
          ) : loading ? (
            <Skeleton className="h-32 w-full rounded-xl" />
          ) : (
            <p className="py-6 text-center text-sm text-muted-foreground">{t('shop.common.empty')}</p>
          )}
        </SectionCard>

        <SectionCard
          title={t('shop.overview.lowStock')}
          actions={
            <Button variant="ghost" size="sm" asChild className="text-muted-foreground">
              <Link to="/shop/catalog">
                {t('shop.common.viewAll')} <ArrowUpRight />
              </Link>
            </Button>
          }
          bodyClassName="p-2"
        >
          {d && d.low_stock.length ? (
            <ul>
              {d.low_stock.slice(0, 6).map((p) => (
                <li key={p.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                  <span className="min-w-0 truncate">{p.name}</span>
                  {p.stock === 0 ? <ToneBadge tone="destructive">{t('shop.overview.soldOut')}</ToneBadge> : <ToneBadge tone="warning">{p.stock}</ToneBadge>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-6 text-center text-sm text-muted-foreground">{loading ? '…' : t('shop.overview.stockOk')}</p>
          )}
        </SectionCard>

        <SectionCard title={t('shop.overview.liveEvents')} bodyClassName="p-2">
          {d && d.live_events.length ? (
            <ul>
              {d.live_events.map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                  <span className="min-w-0 truncate">{e.name}</span>
                  <ToneBadge tone="success">{e.type === 'sale' ? `-${e.percent}%` : `+${e.percent}%`}</ToneBadge>
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-6 text-center text-sm text-muted-foreground">{loading ? '…' : t('shop.overview.noEvents')}</p>
          )}
        </SectionCard>
      </div>

      <SectionCard
        title={t('shop.overview.recentOrders')}
        actions={
          <Button variant="ghost" size="sm" asChild className="text-muted-foreground">
            <Link to="/shop/orders">
              {t('shop.common.viewAll')} <ArrowUpRight />
            </Link>
          </Button>
        }
        className="mt-4"
      >
        {loading ? (
          <div className="space-y-3 p-5">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full rounded-lg" />
            ))}
          </div>
        ) : !d?.recent_orders.length ? (
          <EmptyState icon={Inbox} title={t('shop.overview.noOrders')} />
        ) : (
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-5">{t('shop.common.code')}</TableHead>
                <TableHead>{t('shop.common.product')}</TableHead>
                <TableHead>{t('shop.common.customer')}</TableHead>
                <TableHead className="text-right">{t('shop.common.total')}</TableHead>
                <TableHead>{t('shop.common.status')}</TableHead>
                <TableHead className="pr-5 text-right">{t('shop.common.time')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.recent_orders.map((o) => (
                <TableRow key={o.id}>
                  <TableCell className="pl-5 font-mono text-xs">{o.code}</TableCell>
                  <TableCell className="max-w-64 truncate">
                    {o.product_name} ×{o.quantity}
                  </TableCell>
                  <TableCell className="font-mono text-xs">{o.user_id}</TableCell>
                  <TableCell className="text-right font-medium tabular-nums">{money(o.total)}</TableCell>
                  <TableCell>
                    <OrderStatusBadge status={o.status} />
                  </TableCell>
                  <TableCell className="pr-5 text-right text-xs text-muted-foreground">{dateTime(o.created_at, i18n.language)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </SectionCard>
    </>
  )
}
