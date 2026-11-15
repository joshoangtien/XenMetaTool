import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Plus, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { relativeTime } from '@/shared/lib/format'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Switch } from '@/shared/components/ui/switch'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { Field, MiniStat, money, num, SectionCard, SettingRow, shopApi, shopKeys, ToneBadge, useConfirm, usePrompt, useShopMutation, type GamePrize, type GameState } from '@/modules/shop'

/** Bảng màu phân loại cố định (thứ tự không đổi), dùng cho các ô của vòng quay. */
const SERIES = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300', '#9085e9', '#e66767']
const invalidate = [shopKeys.game, shopKeys.dashboard]

/** Dải màu conic-gradient: mỗi giải chiếm góc tỉ lệ với trọng số. */
function wheelStops(weights: number[]): string[] {
  const total = weights.reduce((s, w) => s + w, 0) || 1
  const out: string[] = []
  let acc = 0
  weights.forEach((w, i) => {
    const from = (acc / total) * 360
    acc += w
    out.push(`${SERIES[i % SERIES.length]} ${from}deg ${(acc / total) * 360}deg`)
  })
  return out
}

/** Chọn ngẫu nhiên theo trọng số (giống bot). */
function pickWeighted(weights: number[]): number {
  let r = Math.random() * weights.reduce((s, w) => s + w, 0)
  for (let i = 0; i < weights.length; i++) {
    if (r < weights[i]) return i
    r -= weights[i]
  }
  return weights.length - 1
}

function Wheel({ prizes, enabled }: { prizes: GamePrize[]; enabled: boolean }) {
  const { t } = useTranslation()
  const [rotation, setRotation] = useState(0)
  const [result, setResult] = useState('')
  const active = prizes.filter((p) => p.is_active && p.weight > 0)
  const total = active.reduce((s, p) => s + p.weight, 0) || 1
  const stops = wheelStops(active.map((p) => p.weight))

  const spin = () => {
    if (!active.length) return void toast.error(t('shop.marketing.noActivePrize'))
    const idx = pickWeighted(active.map((p) => p.weight))
    const before = active.slice(0, idx).reduce((s, p) => s + p.weight, 0)
    const mid = ((before + active[idx].weight / 2) / total) * 360
    setRotation((rot) => rot + 360 * 5 + ((((360 - mid - (rot % 360)) % 360) + 360) % 360))
    setResult('…')
    const p = active[idx]
    setTimeout(() => setResult(`→ ${p.label}${p.amount ? ` · ${money(p.amount)}` : ''}`), 4200)
  }

  return (
    <SectionCard
      title={t('shop.marketing.gamePreview')}
      actions={enabled ? <ToneBadge tone="success">{t('shop.marketing.gameOpen')}</ToneBadge> : <ToneBadge tone="muted">{t('shop.marketing.gameClosed')}</ToneBadge>}
      bodyClassName="grid justify-items-center gap-3 p-6"
    >
      <div className="relative size-64">
        <div className="absolute -top-1 left-1/2 z-10 size-0 -translate-x-1/2 border-x-[10px] border-t-[16px] border-x-transparent border-t-foreground" aria-hidden />
        <div
          className="size-full rounded-full border-4 border-background shadow-lg ring-1 ring-border transition-transform duration-[4000ms] ease-[cubic-bezier(0.16,1,0.3,1)]"
          style={{ background: stops.length ? `conic-gradient(${stops.join(',')})` : 'var(--muted)', transform: `rotate(${rotation}deg)` }}
        />
        <button
          onClick={spin}
          className="absolute top-1/2 left-1/2 grid size-16 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border-4 border-background bg-foreground text-xs font-bold text-background shadow-md"
        >
          {t('shop.marketing.spin')}
        </button>
      </div>
      <p className="text-center text-xs text-muted-foreground">{t('shop.marketing.spinHint')}</p>
      <p className="min-h-5 font-mono text-sm" aria-live="polite">
        {result}
      </p>
      {active.length > 0 && (
        <ul className="flex flex-wrap justify-center gap-x-4 gap-y-1 text-xs">
          {active.map((p, i) => (
            <li key={p.id} className="flex items-center gap-1.5">
              <span className="size-2.5 rounded-sm" style={{ background: SERIES[i % SERIES.length] }} />
              {p.label}
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  )
}

function Config({ data }: { data: GameState }) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<GameState['config'] | null>(null)
  const f = draft ?? data.config
  const save = useShopMutation(shopApi.saveGameConfig, { invalidate, success: t('shop.common.saved'), onSuccess: () => setDraft(null) })
  const { week } = data
  const net = week.collected - week.paid_out
  const active = data.prizes.filter((p) => p.is_active && p.weight > 0)
  const total = active.reduce((s, p) => s + p.weight, 0)
  const expected = total ? active.reduce((s, p) => s + (p.amount * p.weight) / total, 0) : 0

  return (
    <div className="grid gap-4">
      <SectionCard
        title={t('shop.marketing.gameConfig')}
        actions={
          <Button size="sm" disabled={!draft || save.isPending} onClick={() => save.mutate(f)}>
            {t('shop.common.save')}
          </Button>
        }
        bodyClassName="grid gap-4 p-4 sm:grid-cols-2"
      >
        <div className="rounded-xl border px-4 sm:col-span-2">
          <SettingRow title={t('shop.marketing.gameEnabled')} control={<Switch checked={f.enabled} onCheckedChange={(v) => setDraft({ ...f, enabled: v })} />} />
        </div>
        <Field label={t('shop.marketing.spinsPerDay')}>
          <Input type="number" min={1} max={100} value={f.spins_per_day} onChange={(e) => setDraft({ ...f, spins_per_day: Number(e.target.value) })} />
        </Field>
        <Field label={t('shop.marketing.cost')}>
          <Input type="number" min={0} step={500} value={f.cost} onChange={(e) => setDraft({ ...f, cost: Number(e.target.value) })} />
        </Field>
      </SectionCard>
      <SectionCard title={t('shop.marketing.week')} bodyClassName="grid gap-3 p-4">
        <div className="grid grid-cols-3 gap-3">
          <MiniStat label={t('shop.marketing.spins')} value={num(week.spins)} />
          <MiniStat label={t('shop.marketing.collected')} value={money(week.collected)} />
          <MiniStat label={t('shop.marketing.paidOut')} value={money(week.paid_out)} />
        </div>
        <p className="text-xs text-muted-foreground">
          {t('shop.marketing.net', { amount: `${net >= 0 ? '+' : ''}${money(net)}` })}
          {data.config.cost > 0 && active.length > 0 && <> · {t('shop.marketing.expected', { amount: money(expected), cost: money(data.config.cost) })}</>}
        </p>
      </SectionCard>
    </div>
  )
}

/** Ô sửa nhanh trong bảng: lưu khi rời ô (blur) nếu giá trị đổi. */
function CellInput({ value, type = 'text', onSave, className }: { value: string | number; type?: 'text' | 'number'; onSave: (v: string) => void; className?: string }) {
  const [v, setV] = useState(String(value))
  return (
    <Input
      type={type}
      className={className}
      value={v}
      onChange={(e) => setV(e.target.value)}
      onBlur={() => v !== String(value) && onSave(v)}
      onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
    />
  )
}

function Prizes({ prizes }: { prizes: GamePrize[] }) {
  const { t } = useTranslation()
  const [confirm, confirmUi] = useConfirm()
  const [prompt, promptUi] = usePrompt()
  const total = prizes.filter((p) => p.is_active && p.weight > 0).reduce((s, p) => s + p.weight, 0) || 1
  const update = useShopMutation((b: { id: number; patch: Partial<GamePrize> }) => shopApi.updatePrize(b.id, b.patch), { invalidate, success: t('shop.common.saved') })
  const add = useShopMutation(shopApi.addPrize, { invalidate, success: t('shop.common.saved') })
  const remove = useShopMutation(shopApi.deletePrize, { invalidate, success: t('shop.common.deleted') })

  const askAdd = async () => {
    const v = await prompt({
      title: t('shop.marketing.addPrize'),
      fields: [
        { name: 'label', label: t('shop.marketing.prizeLabel'), required: true, maxLength: 64, placeholder: t('shop.marketing.prizeLabelPlaceholder') },
        { name: 'amount', label: t('shop.marketing.prizeAmount'), hint: t('shop.marketing.prizeAmountHint'), type: 'number', required: true, min: 0, step: 500, value: '1000' },
        { name: 'weight', label: t('shop.marketing.weight'), hint: t('shop.marketing.weightHint'), type: 'number', required: true, min: 0, value: '10' },
      ],
      confirmText: t('shop.common.add'),
    })
    if (v) add.mutate({ label: v.label.trim(), amount: Number(v.amount), weight: Number(v.weight) })
  }

  return (
    <SectionCard
      title={t('shop.marketing.prizes')}
      actions={
        <Button size="sm" onClick={askAdd}>
          <Plus /> {t('shop.marketing.addPrize')}
        </Button>
      }
    >
      {prizes.length === 0 ? (
        <p className="p-5 text-sm text-muted-foreground">{t('shop.marketing.noPrizes')}</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-5">{t('shop.marketing.prizeLabel')}</TableHead>
              <TableHead className="text-right">{t('shop.marketing.prizeAmount')}</TableHead>
              <TableHead className="text-right">{t('shop.marketing.weight')}</TableHead>
              <TableHead className="text-right">{t('shop.marketing.chance')}</TableHead>
              <TableHead>{t('shop.common.on')}</TableHead>
              <TableHead className="pr-5" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {prizes.map((p) => (
              <TableRow key={`${p.id}-${p.label}-${p.amount}-${p.weight}`}>
                <TableCell className="pl-5">
                  <CellInput className="h-8 min-w-36" value={p.label} onSave={(v) => v.trim() && update.mutate({ id: p.id, patch: { label: v.trim() } })} />
                </TableCell>
                <TableCell className="text-right">
                  <CellInput type="number" className="ml-auto h-8 w-28 text-right" value={p.amount} onSave={(v) => update.mutate({ id: p.id, patch: { amount: Number(v) } })} />
                </TableCell>
                <TableCell className="text-right">
                  <CellInput type="number" className="ml-auto h-8 w-20 text-right" value={p.weight} onSave={(v) => update.mutate({ id: p.id, patch: { weight: Number(v) } })} />
                </TableCell>
                <TableCell className="text-right tabular-nums">{p.is_active && p.weight > 0 ? `${((p.weight / total) * 100).toFixed(1)}%` : '—'}</TableCell>
                <TableCell>
                  <Switch checked={p.is_active} onCheckedChange={(v) => update.mutate({ id: p.id, patch: { is_active: v } })} />
                </TableCell>
                <TableCell className="pr-5 text-right">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-8 text-destructive hover:text-destructive"
                    aria-label={t('shop.common.delete')}
                    onClick={async () => {
                      if (await confirm({ title: t('shop.marketing.deletePrize'), message: t('shop.marketing.deletePrizeMsg', { name: p.label }), confirmText: t('shop.common.delete'), danger: true }))
                        remove.mutate(p.id)
                    }}
                  >
                    <Trash2 />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {confirmUi}
      {promptUi}
    </SectionCard>
  )
}

export function Game() {
  const { t, i18n } = useTranslation()
  const { data } = useQuery({ queryKey: shopKeys.game, queryFn: shopApi.game })
  if (!data) return <Skeleton className="h-96 w-full rounded-2xl" />

  return (
    <div className="grid gap-4">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <Wheel prizes={data.prizes} enabled={data.config.enabled} />
        <Config data={data} />
      </div>
      <Prizes prizes={data.prizes} />
      <SectionCard title={t('shop.marketing.recentSpins')}>
        {data.recent.length === 0 ? (
          <p className="p-5 text-sm text-muted-foreground">{t('shop.marketing.noSpins')}</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-5">{t('shop.common.customer')}</TableHead>
                <TableHead>{t('shop.marketing.prizeLabel')}</TableHead>
                <TableHead className="text-right">{t('shop.marketing.fee')}</TableHead>
                <TableHead className="text-right">{t('shop.marketing.prize')}</TableHead>
                <TableHead className="pr-5 text-right">{t('shop.common.time')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.recent.map((s) => (
                <TableRow key={s.id}>
                  <TableCell className="pl-5 font-mono text-xs">{s.user_id}</TableCell>
                  <TableCell>{s.prize_label}</TableCell>
                  <TableCell className="text-right tabular-nums">{money(s.cost)}</TableCell>
                  <TableCell className="text-right font-medium tabular-nums">{s.amount ? `+${money(s.amount)}` : '—'}</TableCell>
                  <TableCell className="pr-5 text-right text-xs text-muted-foreground">{relativeTime(s.created_at, i18n.language) ?? '—'}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </SectionCard>
    </div>
  )
}
