import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Inbox } from 'lucide-react'
import { dateTime } from '@/shared/lib/format'
import { EmptyState, PageHeader } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import {
  FilterTabs,
  KV,
  money,
  OrderStatusBadge,
  Pager,
  Panel,
  PanelSection,
  Pre,
  rowProps,
  SearchBox,
  SectionCard,
  shopApi,
  shopKeys,
  Textarea,
  ToneBadge,
  useDebounced,
  usePrompt,
  useShopMutation,
  type OrderStatus,
} from '@/modules/shop'

type Filter = '' | OrderStatus
const STATUSES: OrderStatus[] = ['awaiting_payment', 'pending', 'completed', 'cancelled', 'expired']
const invalidate = [shopKeys.orders, shopKeys.dashboard, shopKeys.products, shopKeys.customers]

function OrderPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const dt = (iso: string | null) => (iso ? dateTime(iso, i18n.language) : '—')
  const { data: o } = useQuery({ queryKey: [...shopKeys.orders, 'detail', id], queryFn: () => shopApi.order(id) })
  const [content, setContent] = useState('')
  const [prompt, promptUi] = usePrompt()
  const deliver = useShopMutation(() => shopApi.deliver(id, content.trim()), { invalidate, success: t('shop.orders.deliveredOk'), onSuccess: onClose })
  const cancel = useShopMutation((reason: string) => shopApi.cancelOrder(id, reason), {
    invalidate,
    success: () => (o?.status === 'awaiting_payment' ? t('shop.orders.cancelledUnpaid') : t('shop.orders.cancelledPaid')),
    onSuccess: onClose,
  })
  const canCancel = o && o.status !== 'cancelled' && o.status !== 'expired'

  const askCancel = async () => {
    if (!o) return
    const unpaid = o.status === 'awaiting_payment'
    const v = await prompt({
      title: t('shop.orders.cancelTitle', { code: o.code }),
      message: unpaid
        ? t('shop.orders.cancelUnpaid')
        : `${t('shop.orders.cancelPaid', { amount: money(o.total) })}${o.status === 'completed' ? ` ${t('shop.orders.cancelCompleted')}` : ''}`,
      fields: [{ name: 'reason', label: t('shop.orders.reason'), type: 'textarea', placeholder: t('shop.orders.reasonPlaceholder'), maxLength: 256 }],
      confirmText: t('shop.orders.cancel'),
      danger: true,
    })
    if (v) cancel.mutate(v.reason.trim())
  }

  return (
    <Panel
      open
      wide
      onClose={onClose}
      title={o ? t('shop.orders.title', { code: o.code }) : '…'}
      description={o && <OrderStatusBadge status={o.status} />}
      footer={
        <>
          {canCancel && (
            <Button variant="ghost" className="mr-auto text-destructive hover:text-destructive" disabled={cancel.isPending} onClick={askCancel}>
              {t('shop.orders.cancel')}
            </Button>
          )}
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
          {o?.status === 'pending' && (
            <Button disabled={!content.trim() || deliver.isPending} onClick={() => deliver.mutate(undefined)}>
              {t('shop.orders.deliver')}
            </Button>
          )}
        </>
      }
    >
      {!o ? (
        <Skeleton className="h-60 w-full rounded-xl" />
      ) : (
        <div className="grid gap-5">
          <KV
            rows={[
              [t('shop.common.product'), o.product_name],
              [t('shop.common.qty'), o.quantity],
              [t('shop.orders.unitPrice'), money(o.unit_price)],
              [
                t('shop.orders.discount'),
                <>
                  {money(o.discount)} {o.coupon_code && <code className="rounded bg-muted px-1.5 py-0.5 text-xs">{o.coupon_code}</code>}
                </>,
              ],
              [t('shop.common.total'), <b key="t">{money(o.total)}</b>],
              [t('shop.common.customer'), <span className="font-mono">{o.user_id}</span>],
              [t('shop.orders.createdAt'), dt(o.created_at)],
              [t('shop.orders.completedAt'), dt(o.completed_at)],
              [
                t('shop.orders.warranty'),
                <span className="flex flex-wrap items-center gap-2">
                  {o.warranty_label}
                  {o.warranty_until && (
                    <>
                      <span className="text-muted-foreground">{t('shop.orders.warrantyUntil', { date: dt(o.warranty_until) })}</span>
                      {o.warranty_active ? <ToneBadge tone="success">{t('shop.orders.warrantyActive')}</ToneBadge> : <ToneBadge tone="muted">{t('shop.orders.warrantyExpired')}</ToneBadge>}
                    </>
                  )}
                </span>,
              ],
              ...(o.status === 'awaiting_payment' ? [[t('shop.orders.holdUntil'), dt(o.expires_at)] as [string, string]] : []),
              ...(o.status === 'cancelled' && o.note ? [[t('shop.orders.cancelReason'), o.note] as [string, string]] : []),
            ]}
          />
          {o.items.length > 0 && (
            <PanelSection title={t('shop.orders.delivered', { count: o.items.length })}>
              <Pre>{o.items.join('\n')}</Pre>
            </PanelSection>
          )}
          {o.status === 'pending' && (
            <PanelSection title={t('shop.orders.deliver')} hint={t('shop.orders.deliverHint')}>
              <Textarea className="min-h-28" placeholder={t('shop.orders.deliverPlaceholder')} value={content} onChange={(e) => setContent(e.target.value)} />
            </PanelSection>
          )}
        </div>
      )}
      {promptUi}
    </Panel>
  )
}

export default function ShopOrders() {
  const { t, i18n } = useTranslation()
  const [params, setParams] = useSearchParams()
  const status = (params.get('status') ?? '') as Filter
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<number | null>(null)
  const query = useDebounced(q.trim())
  const { data, isPending } = useQuery({
    queryKey: [...shopKeys.orders, 'list', status, query, page],
    queryFn: () => shopApi.orders({ status, q: query, page }),
    placeholderData: keepPreviousData,
  })

  return (
    <>
      <PageHeader title={t('shopOrders.title')} description={t('shopOrders.subtitle')} />
      <SectionCard
        title={
          <FilterTabs<Filter>
            value={status}
            onChange={(v) => {
              setParams(v ? { status: v } : {}, { replace: true })
              setPage(1)
            }}
            options={[{ value: '', label: t('shop.common.all') }, ...STATUSES.map((s) => ({ value: s, label: t(`shop.orderStatus.${s}`) }))]}
          />
        }
        actions={
          <SearchBox
            value={q}
            onChange={(v) => {
              setQ(v)
              setPage(1)
            }}
            placeholder={t('shop.orders.search')}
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
          <EmptyState icon={Inbox} title={t('shop.orders.empty')} />
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-5">{t('shop.common.code')}</TableHead>
                  <TableHead>{t('shop.common.product')}</TableHead>
                  <TableHead>{t('shop.common.customer')}</TableHead>
                  <TableHead className="text-right">{t('shop.common.qty')}</TableHead>
                  <TableHead className="text-right">{t('shop.common.total')}</TableHead>
                  <TableHead>{t('shop.common.status')}</TableHead>
                  <TableHead className="pr-5 text-right">{t('shop.common.time')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((o) => (
                  <TableRow key={o.id} {...rowProps(() => setOpen(o.id))}>
                    <TableCell className="pl-5 font-mono text-xs font-medium">{o.code}</TableCell>
                    <TableCell className="max-w-64 truncate">{o.product_name}</TableCell>
                    <TableCell className="font-mono text-xs">{o.user_id}</TableCell>
                    <TableCell className="text-right tabular-nums">{o.quantity}</TableCell>
                    <TableCell className="text-right font-medium tabular-nums">{money(o.total)}</TableCell>
                    <TableCell>
                      <OrderStatusBadge status={o.status} />
                    </TableCell>
                    <TableCell className="pr-5 text-right text-xs text-muted-foreground">{dateTime(o.created_at, i18n.language)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pager page={data.page} pages={data.pages} onPage={setPage} />
          </>
        )}
      </SectionCard>
      {open !== null && <OrderPanel id={open} onClose={() => setOpen(null)} />}
    </>
  )
}
