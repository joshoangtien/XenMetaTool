import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Users } from 'lucide-react'
import { dateTime, relativeTime } from '@/shared/lib/format'
import { EmptyState, PageHeader } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import {
  FilterTabs,
  KV,
  MiniStat,
  money,
  OrderStatusBadge,
  Pager,
  Panel,
  PanelSection,
  rowProps,
  SearchBox,
  SectionCard,
  shopApi,
  shopKeys,
  ToneBadge,
  useConfirm,
  useDebounced,
  usePrompt,
  useShopMutation,
} from '@/modules/shop'
import { cn } from '@/shared/lib/utils'

type Filter = 'newest' | 'balance' | 'banned'
const invalidate = [shopKeys.customers, shopKeys.dashboard, shopKeys.money, shopKeys.transactions]

function CustomerPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const dt = (iso: string | null) => (iso ? dateTime(iso, i18n.language) : '—')
  const { data: u } = useQuery({ queryKey: [...shopKeys.customers, 'detail', id], queryFn: () => shopApi.customer(id) })
  const [confirm, confirmUi] = useConfirm()
  const [prompt, promptUi] = usePrompt()
  const adjust = useShopMutation((b: { amount: number; note: string }) => shopApi.adjustBalance(id, b.amount, b.note), { invalidate, success: t('shop.customers.adjusted') })
  const ban = useShopMutation((banned: boolean) => shopApi.ban(id, banned), { invalidate, success: (_, banned) => (banned ? t('shop.customers.bannedOk') : t('shop.customers.unbannedOk')) })
  const name = u?.full_name || String(id)

  const askAdjust = async () => {
    if (!u) return
    const v = await prompt({
      title: t('shop.customers.adjust'),
      message: t('shop.customers.adjustMsg', { name, id, balance: money(u.balance) }),
      fields: [
        {
          name: 'mode',
          label: t('shop.customers.action'),
          type: 'select',
          options: [
            ['add', t('shop.customers.add')],
            ['sub', t('shop.customers.sub')],
          ],
        },
        { name: 'amount', label: t('shop.common.amount'), type: 'number', required: true, min: 1, step: 1000, placeholder: t('shop.customers.amountPlaceholder') },
        { name: 'note', label: t('shop.common.note'), maxLength: 200, placeholder: t('shop.customers.notePlaceholder') },
      ],
      confirmText: t('shop.common.save'),
    })
    if (!v) return
    const amount = Number(v.amount) * (v.mode === 'sub' ? -1 : 1)
    adjust.mutate({ amount, note: v.note.trim() })
  }
  const askBan = async () => {
    if (!u) return
    const ok = await confirm({
      title: u.is_banned ? t('shop.customers.unbanTitle') : t('shop.customers.banTitle'),
      message: u.is_banned ? t('shop.customers.unbanMsg', { name }) : t('shop.customers.banMsg', { name }),
      confirmText: u.is_banned ? t('shop.customers.unban') : t('shop.customers.ban'),
      danger: !u.is_banned,
    })
    if (ok) ban.mutate(!u.is_banned)
  }

  return (
    <Panel
      open
      wide
      onClose={onClose}
      title={u ? name : '…'}
      description={
        u && (
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono">{u.id}</span>
            {u.username && <span>@{u.username}</span>}
            {u.is_banned && <ToneBadge tone="destructive">{t('shop.customers.statusBanned')}</ToneBadge>}
          </span>
        )
      }
      footer={
        <>
          {u && (
            <Button variant="ghost" className={cn('mr-auto', !u.is_banned && 'text-destructive hover:text-destructive')} disabled={ban.isPending} onClick={askBan}>
              {u.is_banned ? t('shop.customers.unban') : t('shop.customers.ban')}
            </Button>
          )}
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
          <Button disabled={!u || adjust.isPending} onClick={askAdjust}>
            {t('shop.customers.adjust')}
          </Button>
        </>
      }
    >
      {!u ? (
        <Skeleton className="h-60 w-full rounded-xl" />
      ) : (
        <div className="grid gap-5">
          <div className="grid grid-cols-2 gap-3">
            <MiniStat label={t('shop.customers.balance')} value={money(u.balance)} />
            <MiniStat label={t('shop.customers.spent')} value={money(u.total_spent)} hint={t('shop.customers.referrals', { count: u.referrals })} />
          </div>
          <KV
            rows={[
              [t('shop.customers.joined'), dt(u.created_at)],
              [t('shop.customers.lastSeen'), dt(u.last_seen_at)],
              [t('shop.customers.referrer'), <span className="font-mono">{u.referrer_id ?? '—'}</span>],
            ]}
          />
          <PanelSection title={t('shop.customers.recentOrders')}>
            {u.orders.length ? (
              <ul className="divide-y rounded-xl border">
                {u.orders.map((o) => (
                  <li key={o.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
                    <span className="min-w-0 truncate">
                      <span className="font-mono text-xs">{o.code}</span> · {o.product_name} ×{o.quantity}
                    </span>
                    <span className="flex items-center gap-2">
                      <span className="tabular-nums">{money(o.total)}</span>
                      <OrderStatusBadge status={o.status} />
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">{t('shop.customers.noOrders')}</p>
            )}
          </PanelSection>
          <PanelSection title={t('shop.customers.ledger')}>
            {u.transactions.length ? (
              <div className="overflow-hidden rounded-xl border">
                <Table>
                  <TableHeader>
                    <TableRow className="hover:bg-transparent">
                      <TableHead className="pl-3">{t('shop.common.time')}</TableHead>
                      <TableHead>{t('shop.customers.type')}</TableHead>
                      <TableHead className="text-right">{t('shop.common.amount')}</TableHead>
                      <TableHead className="pr-3 text-right">{t('shop.customers.balanceAfter')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {u.transactions.map((tx) => (
                      <TableRow key={tx.id}>
                        <TableCell className="pl-3 text-xs text-muted-foreground">{dt(tx.created_at)}</TableCell>
                        <TableCell>
                          {t(`shop.txType.${tx.type}` as 'shop.txType.topup', { defaultValue: tx.type })}
                          {tx.note && <div className="text-xs text-muted-foreground">{tx.note}</div>}
                        </TableCell>
                        <TableCell className={cn('text-right font-medium tabular-nums', tx.amount > 0 ? 'text-success' : 'text-destructive')}>
                          {tx.amount > 0 ? '+' : ''}
                          {money(tx.amount)}
                        </TableCell>
                        <TableCell className="pr-3 text-right tabular-nums">{money(tx.balance_after)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">{t('shop.customers.noTx')}</p>
            )}
          </PanelSection>
        </div>
      )}
      {confirmUi}
      {promptUi}
    </Panel>
  )
}

export default function ShopCustomers() {
  const { t, i18n } = useTranslation()
  const [filter, setFilter] = useState<Filter>('newest')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<number | null>(null)
  const query = useDebounced(q.trim())
  const params = { q: query, page, sort: filter === 'balance' ? 'balance' : '', banned: filter === 'banned' ? '1' : '' }
  const { data, isPending } = useQuery({ queryKey: [...shopKeys.customers, 'list', params], queryFn: () => shopApi.customers(params), placeholderData: keepPreviousData })

  return (
    <>
      <PageHeader title={t('shopCustomers.title')} description={t('shopCustomers.subtitle')} />
      <SectionCard
        title={
          <FilterTabs<Filter>
            value={filter}
            onChange={(v) => {
              setFilter(v)
              setPage(1)
            }}
            options={[
              { value: 'newest', label: t('shop.customers.newest') },
              { value: 'balance', label: t('shop.customers.richest') },
              { value: 'banned', label: t('shop.customers.banned') },
            ]}
          />
        }
        actions={
          <SearchBox
            value={q}
            onChange={(v) => {
              setQ(v)
              setPage(1)
            }}
            placeholder={t('shop.customers.search')}
          />
        }
      >
        {isPending ? (
          <div className="space-y-3 p-5">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full rounded-lg" />
            ))}
          </div>
        ) : !data?.items.length ? (
          <EmptyState icon={Users} title={t('shop.customers.empty')} />
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-5">ID</TableHead>
                  <TableHead>{t('shop.common.name')}</TableHead>
                  <TableHead>{t('shop.customers.username')}</TableHead>
                  <TableHead className="text-right">{t('shop.customers.balance')}</TableHead>
                  <TableHead>{t('shop.common.status')}</TableHead>
                  <TableHead className="pr-5 text-right">{t('shop.customers.lastSeen')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((u) => (
                  <TableRow key={u.id} {...rowProps(() => setOpen(u.id))}>
                    <TableCell className="pl-5 font-mono text-xs">{u.id}</TableCell>
                    <TableCell className="max-w-56 truncate font-medium">{u.full_name}</TableCell>
                    <TableCell className="text-muted-foreground">{u.username ? `@${u.username}` : '—'}</TableCell>
                    <TableCell className="text-right font-medium tabular-nums">{money(u.balance)}</TableCell>
                    <TableCell>
                      {u.is_banned ? <ToneBadge tone="destructive">{t('shop.customers.statusBanned')}</ToneBadge> : <ToneBadge tone="success">{t('shop.customers.statusActive')}</ToneBadge>}
                    </TableCell>
                    <TableCell className="pr-5 text-right text-xs text-muted-foreground">{relativeTime(u.last_seen_at, i18n.language) ?? dateTime(u.last_seen_at, i18n.language)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pager page={data.page} pages={data.pages} onPage={setPage} />
          </>
        )}
      </SectionCard>
      {open !== null && <CustomerPanel id={open} onClose={() => setOpen(null)} />}
    </>
  )
}
