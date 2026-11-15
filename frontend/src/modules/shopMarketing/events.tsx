import { useState } from 'react'
import { motion } from 'motion/react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Plus, Sparkles } from 'lucide-react'
import { dateTime } from '@/shared/lib/format'
import { EmptyState, item } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Switch } from '@/shared/components/ui/switch'
import {
  EVENT_TONE,
  Field,
  fromLocalInput,
  Panel,
  SettingRow,
  shopApi,
  shopKeys,
  toLocalInput,
  ToneBadge,
  useConfirm,
  useShopMutation,
  type Category,
  type ShopEvent,
} from '@/modules/shop'
import { cn } from '@/shared/lib/utils'

const ALL = '__all__'
const QUICK = [
  ['h2', 2],
  ['h24', 24],
  ['d3', 72],
  ['d7', 168],
] as const
const invalidate = [shopKeys.events, shopKeys.dashboard]

function EventForm({ event: e, categories, onClose }: { event: ShopEvent | null; categories: Category[]; onClose: () => void }) {
  const { t } = useTranslation()
  const [confirm, confirmUi] = useConfirm()
  const now = new Date()
  const [f, setF] = useState({
    name: e?.name ?? '',
    type: e?.type ?? ('sale' as ShopEvent['type']),
    percent: e?.percent ?? 10,
    category_id: e?.category_id ?? null,
    starts_at: toLocalInput(e?.starts_at ?? now.toISOString()),
    ends_at: toLocalInput(e?.ends_at ?? new Date(now.getTime() + 24 * 3600e3).toISOString()),
  })
  const save = useShopMutation(
    () => {
      const body = { ...f, name: f.name.trim(), category_id: f.type === 'sale' ? f.category_id : null, starts_at: fromLocalInput(f.starts_at)!, ends_at: fromLocalInput(f.ends_at)! }
      return e ? shopApi.updateEvent(e.id, body) : shopApi.createEvent(body)
    },
    { invalidate, success: t('shop.common.saved'), onSuccess: onClose },
  )
  const remove = useShopMutation(() => shopApi.deleteEvent(e!.id), { invalidate, success: t('shop.common.deleted'), onSuccess: onClose })
  const announce = useShopMutation(() => shopApi.announceEvent(e!.id), { success: (r) => t('shop.common.queued', { count: r.queued }) })
  const valid = f.name.trim() && f.percent >= 1 && f.percent <= 200 && f.starts_at && f.ends_at && f.ends_at > f.starts_at

  return (
    <Panel
      open
      onClose={onClose}
      title={e ? t('shop.marketing.editEvent') : t('shop.marketing.newEvent')}
      footer={
        <>
          {e && (
            <Button
              variant="ghost"
              className="mr-auto text-destructive hover:text-destructive"
              disabled={remove.isPending}
              onClick={async () => {
                if (await confirm({ title: t('shop.marketing.deleteEvent'), message: t('shop.marketing.deleteEventMsg', { name: e.name }), confirmText: t('shop.common.delete'), danger: true }))
                  remove.mutate(undefined)
              }}
            >
              {t('shop.common.delete')}
            </Button>
          )}
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
          <Button disabled={!valid || save.isPending} onClick={() => save.mutate(undefined)}>
            {e ? t('shop.common.save') : t('shop.common.add')}
          </Button>
        </>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t('shop.marketing.eventName')} className="sm:col-span-2">
          <Input maxLength={128} placeholder={t('shop.marketing.eventNamePlaceholder')} value={f.name} onChange={(ev) => setF({ ...f, name: ev.target.value })} />
        </Field>
        <Field label={t('shop.marketing.eventType')}>
          <Select value={f.type} onValueChange={(v) => setF({ ...f, type: v as ShopEvent['type'] })}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="sale">{t('shop.marketing.typeSale')}</SelectItem>
              <SelectItem value="topup_bonus">{t('shop.marketing.typeBonus')}</SelectItem>
            </SelectContent>
          </Select>
        </Field>
        <Field label={t('shop.marketing.percent')}>
          <Input type="number" min={1} max={200} value={f.percent} onChange={(ev) => setF({ ...f, percent: Number(ev.target.value) })} />
        </Field>
        {f.type === 'sale' && (
          <Field label={t('shop.marketing.appliesTo')} className="sm:col-span-2">
            <Select value={f.category_id == null ? ALL : String(f.category_id)} onValueChange={(v) => setF({ ...f, category_id: v === ALL ? null : Number(v) })}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>{t('shop.marketing.wholeShop')}</SelectItem>
                {categories.map((c) => (
                  <SelectItem key={c.id} value={String(c.id)}>
                    {c.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
        )}
        <Field label={t('shop.marketing.startsAt')}>
          <Input type="datetime-local" value={f.starts_at} onChange={(ev) => setF({ ...f, starts_at: ev.target.value })} />
        </Field>
        <Field label={t('shop.marketing.endsAt')}>
          <Input type="datetime-local" value={f.ends_at} aria-invalid={f.ends_at <= f.starts_at} onChange={(ev) => setF({ ...f, ends_at: ev.target.value })} />
        </Field>
        <div className="flex flex-wrap items-center gap-2 sm:col-span-2">
          <span className="text-xs text-muted-foreground">{t('shop.marketing.quick')}:</span>
          {QUICK.map(([k, h]) => (
            <Button
              key={k}
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                const start = new Date()
                setF({ ...f, starts_at: toLocalInput(start.toISOString()), ends_at: toLocalInput(new Date(start.getTime() + h * 3600e3).toISOString()) })
              }}
            >
              {t(`shop.marketing.hours.${k}`)}
            </Button>
          ))}
        </div>
        <p className="text-xs text-muted-foreground sm:col-span-2">{t('shop.marketing.eventHint')}</p>
        {e && (
          <div className="rounded-xl border px-4 sm:col-span-2">
            <SettingRow
              title={t('shop.marketing.announce')}
              hint={t('shop.marketing.announceHint')}
              control={
                <Button
                  size="sm"
                  variant="outline"
                  disabled={announce.isPending}
                  onClick={async (ev) => {
                    ev.preventDefault()
                    if (await confirm({ title: t('shop.marketing.announce'), message: t('shop.marketing.announceMsg', { name: e.name }), confirmText: t('shop.common.send') })) announce.mutate(undefined)
                  }}
                >
                  {t('shop.common.send')}
                </Button>
              }
            />
          </div>
        )}
      </div>
      {confirmUi}
    </Panel>
  )
}

export function Events() {
  const { t, i18n } = useTranslation()
  const { data: events, isPending } = useQuery({ queryKey: shopKeys.events, queryFn: shopApi.events })
  const { data: categories = [] } = useQuery({ queryKey: shopKeys.categories, queryFn: shopApi.categories })
  const [editing, setEditing] = useState<ShopEvent | null | undefined>(undefined)
  const toggle = useShopMutation((b: { id: number; on: boolean }) => shopApi.updateEvent(b.id, { is_active: b.on }), {
    invalidate,
    success: (_, b) => (b.on ? t('shop.marketing.eventOn') : t('shop.marketing.eventOff')),
  })
  const catName = (id: number | null) => categories.find((c) => c.id === id)?.name ?? '?'

  return (
    <>
      <div className="mb-4 flex justify-end">
        <Button onClick={() => setEditing(null)} className="rounded-xl shadow-md shadow-primary/25">
          <Plus /> {t('shop.marketing.addEvent')}
        </Button>
      </div>
      {isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-52 rounded-2xl" />
          ))}
        </div>
      ) : !events?.length ? (
        <Card className="rounded-2xl shadow-soft">
          <EmptyState icon={Sparkles} title={t('shop.marketing.noEvents')} hint={t('shop.marketing.noEventsHint')} />
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {events.map((e) => {
            const isSale = e.type === 'sale'
            return (
              <motion.div key={e.id} variants={item} initial="hidden" animate="show" className={cn('flex flex-col gap-3 rounded-2xl border bg-card p-5 shadow-soft', e.state === 'live' && 'border-success/40')}>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs text-muted-foreground">{isSale ? t('shop.marketing.sale') : t('shop.marketing.topupBonus')}</span>
                  <ToneBadge tone={EVENT_TONE[e.state] ?? 'muted'}>{t(`shop.eventState.${e.state}`)}</ToneBadge>
                </div>
                <div className="text-4xl font-semibold tracking-tight tabular-nums">
                  {isSale ? '−' : '+'}
                  {e.percent}%
                </div>
                <div>
                  <div className="font-medium">{e.name}</div>
                  <div className="text-xs text-muted-foreground">
                    {isSale ? (e.category_id ? t('shop.marketing.categoryScope', { name: catName(e.category_id) }) : t('shop.marketing.wholeShop')) : t('shop.marketing.allTopups')}
                  </div>
                </div>
                <div className="text-xs text-muted-foreground tabular-nums">
                  {dateTime(e.starts_at, i18n.language)} → {dateTime(e.ends_at, i18n.language)}
                </div>
                <div className="mt-auto flex items-center justify-between gap-2 border-t pt-3">
                  <label className="flex items-center gap-2 text-sm">
                    <Switch checked={e.is_active} disabled={toggle.isPending} onCheckedChange={(on) => toggle.mutate({ id: e.id, on })} />
                    {t('shop.common.on')}
                  </label>
                  <Button size="sm" variant="outline" onClick={() => setEditing(e)}>
                    {t('shop.common.edit')}
                  </Button>
                </div>
              </motion.div>
            )
          })}
        </div>
      )}
      {editing !== undefined && <EventForm event={editing} categories={categories} onClose={() => setEditing(undefined)} />}
    </>
  )
}
