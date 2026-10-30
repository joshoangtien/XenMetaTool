import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Copy, TriangleAlert } from 'lucide-react'
import { copyText } from '@/core/platform'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import type { GenerateBody, PlanInfo } from './api'

export function GenerateDialog({ plans, pending, onClose, onSubmit }: { plans: PlanInfo[]; pending: boolean; onClose: () => void; onSubmit: (b: GenerateBody) => void }) {
  const { t, i18n } = useTranslation()
  const paid = plans.filter((p) => p.rank > 0)
  const [form, setForm] = useState({ plan: paid[0]?.id ?? 'pro', days: 30, lifetime: false, uses: 1, count: 1, expires: '', note: '' })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit({
      plan: form.plan,
      duration_days: form.lifetime ? null : form.days,
      max_uses: form.uses,
      count: form.count,
      // end of the chosen day, local time
      expires_at: form.expires ? new Date(`${form.expires}T23:59:59`).toISOString() : null,
      note: form.note,
    })
  }
  const num = (k: 'days' | 'uses' | 'count') => (e: { target: { value: string } }) => setForm({ ...form, [k]: Math.max(1, Number(e.target.value) || 1) })

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t('licenses.form.title')}</DialogTitle>
          </DialogHeader>
          <div className="grid gap-2">
            <Label htmlFor="l-plan">{t('licenses.form.plan')}</Label>
            <Select value={form.plan} onValueChange={(plan) => setForm({ ...form, plan })}>
              <SelectTrigger id="l-plan" className="w-full rounded-xl">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {paid.map((p) => (
                  <SelectItem key={p.id} value={p.id}>
                    {i18n.exists(`plans.${p.id}`) ? t(`plans.${p.id}` as 'plans.pro') : p.id}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid gap-2">
            <Label htmlFor="l-days">{t('licenses.form.duration')}</Label>
            <div className="flex items-center gap-3">
              <Input id="l-days" type="number" min={1} max={3650} disabled={form.lifetime} value={form.days} onChange={num('days')} className="rounded-xl" />
              <label className="flex shrink-0 items-center gap-2 text-sm">
                <Checkbox checked={form.lifetime} onCheckedChange={(v) => setForm({ ...form, lifetime: v === true })} />
                {t('licenses.form.lifetime')}
              </label>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-2">
              <Label htmlFor="l-uses">{t('licenses.form.maxUses')}</Label>
              <Input id="l-uses" type="number" min={1} max={10000} value={form.uses} onChange={num('uses')} className="rounded-xl" />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="l-count">{t('licenses.form.count')}</Label>
              <Input id="l-count" type="number" min={1} max={100} value={form.count} onChange={num('count')} className="rounded-xl" />
            </div>
          </div>
          <div className="grid gap-2">
            <Label htmlFor="l-exp">{t('licenses.form.expiresAt')}</Label>
            <Input id="l-exp" type="date" value={form.expires} onChange={(e) => setForm({ ...form, expires: e.target.value })} className="rounded-xl" />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="l-note">{t('licenses.form.note')}</Label>
            <Input id="l-note" maxLength={255} placeholder={t('licenses.form.notePlaceholder')} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} className="rounded-xl" />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t('licenses.form.cancel')}
            </Button>
            <Button type="submit" disabled={pending || form.count > 100}>
              {t('licenses.form.submit')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** Shows freshly generated keys once. Closing requires an explicit acknowledgement. */
export function KeysResultDialog({ keys, onClose }: { keys: string[]; onClose: () => void }) {
  const { t } = useTranslation()
  const copy = async () => {
    try {
      await copyText(keys.join('\n'))
      toast.success(t('licenses.result.copied'))
    } catch (e) {
      toast.error(String(e))
    }
  }
  return (
    <Dialog open onOpenChange={() => {}}>
      <DialogContent className="rounded-2xl sm:max-w-lg" onEscapeKeyDown={(e) => e.preventDefault()} onPointerDownOutside={(e) => e.preventDefault()}>
        <DialogHeader>
          <DialogTitle>{t('licenses.result.title', { count: keys.length })}</DialogTitle>
          <DialogDescription className="flex gap-2 rounded-lg border border-warning/30 bg-warning/10 p-3 text-warning">
            <TriangleAlert className="mt-0.5 size-4 shrink-0" />
            {t('licenses.result.warning')}
          </DialogDescription>
        </DialogHeader>
        <pre className="max-h-64 overflow-auto rounded-xl border bg-muted/40 p-3 font-mono text-sm leading-7 select-all">{keys.join('\n')}</pre>
        <DialogFooter>
          <Button variant="outline" onClick={copy}>
            <Copy /> {t('licenses.result.copyAll')}
          </Button>
          <Button onClick={onClose}>{t('licenses.result.done')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
