import { useCallback, useRef, useState, type ReactNode } from 'react'
import { useMutation, useQueryClient, type QueryKey } from '@tanstack/react-query'
import { toast } from 'sonner'
import { useTranslation } from 'react-i18next'
import { describeError } from '@/core/i18n/errors'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'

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
          <DialogDescription asChild={typeof opts?.message !== 'string'}>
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

