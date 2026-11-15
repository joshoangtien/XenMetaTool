import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useMutation, useQueryClient, type QueryKey } from '@tanstack/react-query'
import { toast } from 'sonner'
import { useTranslation } from 'react-i18next'
import { describeError } from '@/core/i18n/errors'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Field, Textarea } from './components'

/**
 * Mutation chuẩn cho các màn shop: báo lỗi bằng toast (giữ nguyên thông báo tiếng Việt từ backend),
 * báo thành công (nếu có `success`) và làm mới các query liên quan.
 */
export function useShopMutation<TVars, TData>(
  fn: (v: TVars) => Promise<TData>,
  opts: { invalidate?: QueryKey[]; success?: string | ((d: TData, v: TVars) => string | null); onSuccess?: (d: TData, v: TVars) => void } = {},
) {
  const qc = useQueryClient()
  const { t } = useTranslation()
  return useMutation({
    mutationFn: fn,
    onSuccess: (d, v) => {
      for (const key of opts.invalidate ?? []) void qc.invalidateQueries({ queryKey: key })
      const msg = typeof opts.success === 'function' ? opts.success(d, v) : opts.success
      if (msg) toast.success(msg)
      opts.onSuccess?.(d, v)
    },
    onError: (e) => toast.error(t('common.error'), { description: describeError(e) }),
  })
}

/** Khóa query dùng chung giữa các màn shop (đổi hàng ở Kho -> Tổng quan cũng làm mới). */
export const shopKeys = {
  all: ['shop'] as const,
  dashboard: ['shop', 'dashboard'] as const,
  categories: ['shop', 'categories'] as const,
  products: ['shop', 'products'] as const,
  stock: (id: number, status: string) => ['shop', 'stock', id, status] as const,
  layout: ['shop', 'layout'] as const,
  orders: ['shop', 'orders'] as const,
  claims: ['shop', 'claims'] as const,
  customers: ['shop', 'customers'] as const,
  payments: ['shop', 'payments'] as const,
  transactions: ['shop', 'transactions'] as const,
  money: ['shop', 'money'] as const,
  binance: ['shop', 'binance'] as const,
  events: ['shop', 'events'] as const,
  game: ['shop', 'game'] as const,
  rewards: ['shop', 'rewards'] as const,
  coupons: ['shop', 'coupons'] as const,
  reports: ['shop', 'reports'] as const,
  posts: ['shop', 'posts'] as const,
}

type ConfirmOptions = { title: string; message?: ReactNode; confirmText?: string; danger?: boolean }

/** Hộp xác nhận (thay window.confirm). `const [confirm, confirmUi] = useConfirm(); if (await confirm({...})) …` */
export function useConfirm(): [(o: ConfirmOptions) => Promise<boolean>, ReactNode] {
  const { t } = useTranslation()
  const [opts, setOpts] = useState<ConfirmOptions | null>(null)
  const resolver = useRef<(v: boolean) => void>(() => {})
  const confirm = useCallback(
    (o: ConfirmOptions) =>
      new Promise<boolean>((resolve) => {
        resolver.current = resolve
        setOpts(o)
      }),
    [],
  )
  const close = (v: boolean) => {
    resolver.current(v)
    setOpts(null)
  }
  const ui = (
    <Dialog open={!!opts} onOpenChange={(o) => !o && close(false)}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{opts?.title}</DialogTitle>
          <DialogDescription asChild>
            <div className="text-sm text-muted-foreground">{opts?.message}</div>
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="flex-row justify-end gap-2">
          <Button variant="outline" onClick={() => close(false)}>
            {t('shop.common.close')}
          </Button>
          <Button variant={opts?.danger ? 'destructive' : 'default'} onClick={() => close(true)}>
            {opts?.confirmText ?? t('shop.common.ok')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
  return [confirm, ui]
}


export type PromptField = {
  name: string
  label: string
  type?: 'text' | 'textarea' | 'number' | 'select'
  value?: string
  options?: [string, string][]
  required?: boolean
  placeholder?: string
  hint?: string
  min?: number
  max?: number
  step?: number
  maxLength?: number
}
type PromptOptions = { title: string; message?: ReactNode; fields: PromptField[]; confirmText?: string; danger?: boolean }

/**
 * Hộp nhập nhanh vài trường (lý do hủy, ID khách, số tiền…). Trả về giá trị dạng chuỗi hoặc null khi đóng.
 * `const [prompt, promptUi] = usePrompt(); const v = await prompt({ title, fields: [...] })`
 */
export function usePrompt(): [(o: PromptOptions) => Promise<Record<string, string> | null>, ReactNode] {
  const { t } = useTranslation()
  const [opts, setOpts] = useState<PromptOptions | null>(null)
  const [values, setValues] = useState<Record<string, string>>({})
  const resolver = useRef<(v: Record<string, string> | null) => void>(() => {})
  const prompt = useCallback(
    (o: PromptOptions) =>
      new Promise<Record<string, string> | null>((resolve) => {
        resolver.current = resolve
        setValues(Object.fromEntries(o.fields.map((f) => [f.name, f.value ?? (f.type === 'select' ? (f.options?.[0]?.[0] ?? '') : '')])))
        setOpts(o)
      }),
    [],
  )
  const close = (v: Record<string, string> | null) => {
    resolver.current(v)
    setOpts(null)
  }
  const valid = (opts?.fields ?? []).every((f) => {
    const v = (values[f.name] ?? '').trim()
    if (f.required && !v) return false
    if (f.type === 'number' && v) {
      const n = Number(v)
      if (Number.isNaN(n) || (f.min !== undefined && n < f.min) || (f.max !== undefined && n > f.max)) return false
    }
    return true
  })
  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    if (valid) close(values)
  }
  const set = (name: string, v: string) => setValues((o) => ({ ...o, [name]: v }))
  const ui = (
    <Dialog open={!!opts} onOpenChange={(o) => !o && close(null)}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{opts?.title}</DialogTitle>
          <DialogDescription asChild>
            <div className="text-sm text-muted-foreground">{opts?.message}</div>
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-4">
          {opts?.fields.map((f) => (
            <Field key={f.name} label={f.label} hint={f.hint}>
              {f.type === 'textarea' ? (
                <Textarea value={values[f.name] ?? ''} maxLength={f.maxLength} placeholder={f.placeholder} required={f.required} onChange={(e) => set(f.name, e.target.value)} />
              ) : f.type === 'select' ? (
                <Select value={values[f.name]} onValueChange={(v) => set(f.name, v)}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {f.options?.map(([v, l]) => (
                      <SelectItem key={v} value={v}>
                        {l}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <Input
                  type={f.type ?? 'text'}
                  value={values[f.name] ?? ''}
                  min={f.min}
                  max={f.max}
                  step={f.step}
                  maxLength={f.maxLength}
                  placeholder={f.placeholder}
                  required={f.required}
                  onChange={(e) => set(f.name, e.target.value)}
                />
              )}
            </Field>
          ))}
          <DialogFooter className="flex-row justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => close(null)}>
              {t('shop.common.close')}
            </Button>
            <Button type="submit" variant={opts?.danger ? 'destructive' : 'default'} disabled={!valid}>
              {opts?.confirmText ?? t('shop.common.ok')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
  return [prompt, ui]
}

/** Giá trị trễ (ô tìm kiếm gõ xong mới gọi API). */
export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms)
    return () => clearTimeout(id)
  }, [value, ms])
  return v
}
