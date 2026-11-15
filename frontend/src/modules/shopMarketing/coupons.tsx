import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Gift, Trash2 } from 'lucide-react'
import { dateTime } from '@/shared/lib/format'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Switch } from '@/shared/components/ui/switch'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { Field, fromLocalInput, SectionCard, shopApi, shopKeys, useConfirm, useShopMutation } from '@/modules/shop'

const invalidate = [shopKeys.coupons]
const blank = { code: '', percent: 10, max_uses: 0, expires_at: '' }

export function Coupons() {
  const { t, i18n } = useTranslation()
  const { data: coupons, isPending } = useQuery({ queryKey: shopKeys.coupons, queryFn: shopApi.coupons })
  const [confirm, confirmUi] = useConfirm()
  const [f, setF] = useState(blank)
  const create = useShopMutation(() => shopApi.createCoupon({ ...f, code: f.code.trim().toUpperCase(), expires_at: fromLocalInput(f.expires_at) }), {
    invalidate,
    success: t('shop.marketing.created'),
    onSuccess: () => setF(blank),
  })
  const toggle = useShopMutation((b: { id: number; on: boolean }) => shopApi.updateCoupon(b.id, { is_active: b.on }), { invalidate, success: (_, b) => (b.on ? t('shop.common.on') : t('shop.common.off')) })
  const remove = useShopMutation(shopApi.deleteCoupon, { invalidate, success: t('shop.common.deleted') })
  const valid = /^\S{2,32}$/.test(f.code.trim()) && f.percent >= 1 && f.percent <= 100 && f.max_uses >= 0

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
      <SectionCard
        title={t('shop.marketing.newCoupon')}
        actions={
          <Button size="sm" disabled={!valid || create.isPending} onClick={() => create.mutate(undefined)}>
            {t('shop.common.add')}
          </Button>
        }
        bodyClassName="grid gap-4 p-4 sm:grid-cols-2"
      >
        <Field label={t('shop.marketing.couponCode')} className="sm:col-span-2">
          <Input className="font-mono uppercase" maxLength={32} placeholder="SALE10" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} />
        </Field>
        <Field label={t('shop.marketing.couponPercent')}>
          <Input type="number" min={1} max={100} value={f.percent} onChange={(e) => setF({ ...f, percent: Number(e.target.value) })} />
        </Field>
        <Field label={t('shop.marketing.maxUses')}>
          <Input type="number" min={0} value={f.max_uses} onChange={(e) => setF({ ...f, max_uses: Number(e.target.value) })} />
        </Field>
        <Field label={t('shop.marketing.expiresAt')} className="sm:col-span-2">
          <Input type="datetime-local" value={f.expires_at} onChange={(e) => setF({ ...f, expires_at: e.target.value })} />
        </Field>
      </SectionCard>

      <SectionCard title={t('shop.marketing.coupons')}>
        {isPending ? (
          <Skeleton className="m-4 h-32 rounded-xl" />
        ) : !coupons?.length ? (
          <p className="p-5 text-sm text-muted-foreground">{t('shop.marketing.noCoupons')}</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-5">{t('shop.marketing.couponCode')}</TableHead>
                <TableHead className="text-right">{t('shop.marketing.couponPercent')}</TableHead>
                <TableHead className="text-right">{t('shop.marketing.used')}</TableHead>
                <TableHead>{t('shop.marketing.expires')}</TableHead>
                <TableHead>{t('shop.common.on')}</TableHead>
                <TableHead className="pr-5" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {coupons.map((c) => (
                <TableRow key={c.id}>
                  <TableCell className="pl-5">
                    <div className="font-mono font-medium">{c.code}</div>
                    {c.owner_user_id && (
                      <div className="flex items-center gap-1 text-xs text-muted-foreground">
                        <Gift className="size-3" /> {t('shop.marketing.ownedBy', { id: c.owner_user_id })}
                      </div>
                    )}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{c.percent}%</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {c.used_count}/{c.max_uses ?? '∞'}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">{c.expires_at ? dateTime(c.expires_at, i18n.language) : '—'}</TableCell>
                  <TableCell>
                    <Switch checked={c.is_active} onCheckedChange={(on) => toggle.mutate({ id: c.id, on })} />
                  </TableCell>
                  <TableCell className="pr-5 text-right">
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-8 text-destructive hover:text-destructive"
                      aria-label={t('shop.common.delete')}
                      onClick={async () => {
                        if (await confirm({ title: t('shop.marketing.deleteCoupon'), message: t('shop.marketing.deleteCouponMsg', { code: c.code }), confirmText: t('shop.common.delete'), danger: true }))
                          remove.mutate(c.id)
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
      </SectionCard>
      {confirmUi}
    </div>
  )
}
