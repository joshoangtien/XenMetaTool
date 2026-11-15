import { useEffect, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Camera, ShieldCheck } from 'lucide-react'
import { dateTime } from '@/shared/lib/format'
import { EmptyState, PageHeader } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import {
  ClaimStatusBadge,
  Field,
  FilterTabs,
  KV,
  money,
  num,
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
  useConfirm,
  useDebounced,
  usePrompt,
  useShopMutation,
  type ClaimDetail,
  type ClaimStatus,
} from '@/modules/shop'

type Filter = '' | ClaimStatus
const invalidate = [shopKeys.claims, shopKeys.dashboard, shopKeys.products, shopKeys.customers]

/** Ảnh khách gửi: tải bằng token rồi hiện qua object URL. */
function ClaimPhoto({ id }: { id: number }) {
  const { t } = useTranslation()
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    let made: string | null = null
    shopApi
      .claimPhoto(id)
      .then((u) => {
        made = u
        if (alive) setUrl(u)
      })
      .catch(() => {})
    return () => {
      alive = false
      if (made) URL.revokeObjectURL(made)
    }
  }, [id])
  if (!url) return <Skeleton className="h-40 w-full rounded-xl" />
  return (
    <a href={url} target="_blank" rel="noopener noreferrer">
      <img src={url} alt={t('shop.warranty.photo')} className="max-h-80 rounded-xl border object-contain" />
    </a>
  )
}

/** Form xử lý yêu cầu đang mở: trả về phần thân + footer để đặt vào panel. */
function useResolve(c: ClaimDetail, onDone: () => void) {
  const { t } = useTranslation()
  const [confirm, confirmUi] = useConfirm()
  const [prompt, promptUi] = usePrompt()
  const [mode, setMode] = useState<'replace' | 'refund'>('replace')
  const refundable = c.order.total - c.refunded_total
  const [qty, setQty] = useState(Math.min(1, c.stock_available))
  const [rnote, setRnote] = useState('')
  const [rcontent, setRcontent] = useState('')
  const [amount, setAmount] = useState(refundable)
  const [fnote, setFnote] = useState('')
  const name = c.user.full_name || String(c.user_id)

  const replace = useShopMutation(() => shopApi.replaceClaim(c.id, { quantity: qty, content: rcontent, note: rnote }), { invalidate, success: t('shop.warranty.replacedOk'), onSuccess: onDone })
  const refund = useShopMutation(() => shopApi.refundClaim(c.id, { amount, note: fnote }), { invalidate, success: t('shop.warranty.refundedOk'), onSuccess: onDone })
  const reject = useShopMutation((note: string) => shopApi.rejectClaim(c.id, note), { invalidate, success: t('shop.warranty.rejectedOk'), onSuccess: onDone })
  const busy = replace.isPending || refund.isPending || reject.isPending

  const go = async () => {
    if (mode === 'replace') {
      const ok = await confirm({
        title: t('shop.warranty.replace'),
        message: t('shop.warranty.replaceConfirm', { qty, manual: rcontent.trim() ? t('shop.warranty.manualSuffix') : '' }),
        confirmText: t('shop.warranty.replace'),
      })
      if (ok) replace.mutate(undefined)
    } else {
      const ok = await confirm({ title: t('shop.warranty.refund'), message: t('shop.warranty.refundConfirm', { amount: money(amount), name }), confirmText: t('shop.warranty.refund'), danger: true })
      if (ok) refund.mutate(undefined)
    }
  }
  const askReject = async () => {
    const v = await prompt({
      title: t('shop.warranty.rejectTitle'),
      message: t('shop.warranty.rejectMsg', { id: c.id, name }),
      fields: [{ name: 'note', label: t('shop.orders.reason'), type: 'textarea', required: true, maxLength: 500, placeholder: t('shop.warranty.rejectPlaceholder') }],
      confirmText: t('shop.warranty.reject'),
      danger: true,
    })
    if (v) reject.mutate(v.note.trim())
  }
  const valid = mode === 'replace' ? qty > 0 || rcontent.trim().length > 0 : amount > 0 && amount <= refundable

  return {
    footer: (
      <>
        <Button variant="ghost" className="mr-auto text-destructive hover:text-destructive" disabled={busy} onClick={askReject}>
          {t('shop.warranty.reject')}
        </Button>
        <Button variant="outline" onClick={onDone}>
          {t('shop.common.close')}
        </Button>
        <Button disabled={busy || !valid} onClick={go}>
          {mode === 'replace' ? t('shop.warranty.replace') : t('shop.warranty.refund')}
        </Button>
      </>
    ),
    body: (
      <PanelSection
        title={t('shop.warranty.resolve')}
        actions={
          <FilterTabs
            value={mode}
            onChange={setMode}
            options={[
              { value: 'replace', label: t('shop.warranty.replace') },
              { value: 'refund', label: t('shop.warranty.refund') },
            ]}
          />
        }
      >
        {mode === 'replace' ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('shop.warranty.fromStock', { count: num(c.stock_available) })}>
              <Input type="number" min={0} max={c.stock_available} value={qty} onChange={(e) => setQty(Math.max(0, Math.min(c.stock_available, Number(e.target.value))))} />
            </Field>
            <Field label={t('shop.warranty.noteForCustomer')}>
              <Input maxLength={500} placeholder={t('shop.warranty.replaceNotePlaceholder')} value={rnote} onChange={(e) => setRnote(e.target.value)} />
            </Field>
            <Field label={t('shop.warranty.manualContent')} className="sm:col-span-2">
              <Textarea className="font-mono text-xs" value={rcontent} onChange={(e) => setRcontent(e.target.value)} />
            </Field>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('shop.warranty.refundAmount', { max: money(refundable) })}>
              <Input type="number" min={1} max={refundable} step={1000} value={amount} onChange={(e) => setAmount(Number(e.target.value))} aria-invalid={amount > refundable} />
            </Field>
            <Field label={t('shop.common.note')}>
              <Input maxLength={500} value={fnote} onChange={(e) => setFnote(e.target.value)} />
            </Field>
          </div>
        )}
        {confirmUi}
        {promptUi}
      </PanelSection>
    ),
  }
}

function ClaimBody({ c, onClose }: { c: ClaimDetail; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const dt = (iso: string | null) => (iso ? dateTime(iso, i18n.language) : '—')
  const o = c.order
  const isOpen = c.status === 'open'
  const resolve = useResolve(c, onClose)

  return (
    <Panel
      open
      wide
      onClose={onClose}
      title={t('shop.warranty.title', { id: c.id })}
      description={<ClaimStatusBadge status={c.status} />}
      footer={
        isOpen ? (
          resolve.footer
        ) : (
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
        )
      }
    >
      <div className="grid gap-5">
        <div className="grid gap-3">
          <div className="text-sm font-semibold">{t('shop.warranty.reason')}</div>
          <Pre className="font-sans text-sm">{c.reason}</Pre>
          {c.has_photo && <ClaimPhoto id={c.id} />}
        </div>
        <KV
          rows={[
            [
              t('shop.warranty.order'),
              <span className="flex flex-wrap items-center gap-2">
                <span className="font-mono">{o.code}</span> <OrderStatusBadge status={o.status} />
              </span>,
            ],
            [t('shop.common.product'), `${o.product_name} × ${o.quantity}`],
            [
              t('shop.common.total'),
              <>
                {money(o.total)} {c.refunded_total > 0 && <span className="text-muted-foreground">{t('shop.warranty.refunded', { amount: money(c.refunded_total) })}</span>}
              </>,
            ],
            [
              t('shop.common.customer'),
              <>
                {c.user.full_name}{' '}
                <span className="font-mono text-muted-foreground">
                  {c.user_id}
                  {c.user.username ? ` @${c.user.username}` : ''}
                </span>
              </>,
            ],
            [t('shop.orders.warranty'), `${o.warranty_label}${o.warranty_until ? ` — ${t('shop.orders.warrantyUntil', { date: dt(o.warranty_until) })}` : ''}`],
            [t('shop.warranty.boughtAt'), dt(o.created_at)],
            [t('shop.warranty.sentAt'), dt(c.created_at)],
          ]}
        />
        {o.items.length > 0 && (
          <PanelSection title={t('shop.orders.delivered', { count: o.items.length })}>
            <Pre>{o.items.join('\n')}</Pre>
          </PanelSection>
        )}
        {c.history.length > 0 && (
          <PanelSection title={t('shop.warranty.history')}>
            <ul className="divide-y rounded-xl border">
              {c.history.map((h) => (
                <li key={h.id} className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
                  <span>
                    #{h.id} · {dt(h.created_at)}
                  </span>
                  <ClaimStatusBadge status={h.status} />
                </li>
              ))}
            </ul>
          </PanelSection>
        )}
        {isOpen ? (
          resolve.body
        ) : (
          <PanelSection title={t('shop.warranty.result', { date: dt(c.resolved_at) })}>
            {c.refund_amount > 0 && <p className="text-sm">{t('shop.warranty.refundedAmount', { amount: money(c.refund_amount) })}</p>}
            {c.resolution && <Pre>{c.resolution}</Pre>}
          </PanelSection>
        )}
      </div>
    </Panel>
  )
}

function ClaimPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const { data: c } = useQuery({ queryKey: [...shopKeys.claims, 'detail', id], queryFn: () => shopApi.claim(id) })
  if (!c)
    return (
      <Panel open wide onClose={onClose} title="…">
        <Skeleton className="h-60 w-full rounded-xl" />
      </Panel>
    )
  return <ClaimBody key={c.id} c={c} onClose={onClose} />
}

export default function ShopWarranty() {
  const { t, i18n } = useTranslation()
  const [status, setStatus] = useState<Filter>('open')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<number | null>(null)
  const query = useDebounced(q.trim())
  const { data, isPending } = useQuery({
    queryKey: [...shopKeys.claims, 'list', status, query, page],
    queryFn: () => shopApi.claims({ status, q: query, page }),
    placeholderData: keepPreviousData,
  })
  const filters: { value: Filter; label: string }[] = [
    { value: 'open', label: t('shop.claimStatus.open') },
    { value: '', label: t('shop.common.all') },
    { value: 'replaced', label: t('shop.claimStatus.replaced') },
    { value: 'refunded', label: t('shop.claimStatus.refunded') },
    { value: 'rejected', label: t('shop.claimStatus.rejected') },
  ]

  return (
    <>
      <PageHeader title={t('shopWarranty.title')} description={t('shopWarranty.subtitle')} />
      <SectionCard
        title={
          <FilterTabs<Filter>
            value={status}
            onChange={(v) => {
              setStatus(v)
              setPage(1)
            }}
            options={filters}
          />
        }
        actions={
          <SearchBox
            value={q}
            onChange={(v) => {
              setQ(v)
              setPage(1)
            }}
            placeholder={t('shop.warranty.search')}
          />
        }
      >
        {isPending ? (
          <div className="space-y-3 p-5">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full rounded-lg" />
            ))}
          </div>
        ) : !data?.items.length ? (
          <EmptyState icon={ShieldCheck} title={status === 'open' ? t('shop.warranty.empty') : t('shop.common.empty')} />
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-5">#</TableHead>
                  <TableHead>{t('shop.warranty.order')}</TableHead>
                  <TableHead>{t('shop.common.product')}</TableHead>
                  <TableHead>{t('shop.common.customer')}</TableHead>
                  <TableHead>{t('shop.warranty.issue')}</TableHead>
                  <TableHead>{t('shop.common.status')}</TableHead>
                  <TableHead className="pr-5 text-right">{t('shop.warranty.sentAt')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((c) => (
                  <TableRow key={c.id} {...rowProps(() => setOpen(c.id))}>
                    <TableCell className="pl-5 font-mono text-xs font-medium">{c.id}</TableCell>
                    <TableCell className="font-mono text-xs">{c.order.code}</TableCell>
                    <TableCell className="max-w-48 truncate">
                      {c.order.product_name} ×{c.order.quantity}
                    </TableCell>
                    <TableCell>
                      <div className="max-w-40 truncate">{c.user.full_name || c.user_id}</div>
                      <div className="font-mono text-[11px] text-muted-foreground">{c.user_id}</div>
                    </TableCell>
                    <TableCell className="max-w-72">
                      <span className="flex items-center gap-1.5">
                        <span className="truncate text-xs">{c.reason}</span>
                        {c.has_photo && <Camera className="size-3.5 shrink-0 text-muted-foreground" />}
                      </span>
                    </TableCell>
                    <TableCell>
                      <ClaimStatusBadge status={c.status} />
                    </TableCell>
                    <TableCell className="pr-5 text-right text-xs text-muted-foreground">{dateTime(c.created_at, i18n.language)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pager page={data.page} pages={data.pages} onPage={setPage} />
          </>
        )}
      </SectionCard>
      {open !== null && <ClaimPanel id={open} onClose={() => setOpen(null)} />}
    </>
  )
}
