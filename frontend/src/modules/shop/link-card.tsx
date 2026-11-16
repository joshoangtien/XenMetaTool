import { useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Copy, ExternalLink, Send, Unlink } from 'lucide-react'
import { toast } from 'sonner'
import { dateTime } from '@/shared/lib/format'
import { Button } from '@/shared/components/ui/button'
import { shopApi, type LinkStart } from './api'
import { ToneBadge } from './components'
import { useConfirm, useShopMutation } from './hooks'

const linkKey = ['shop', 'account-link'] as const

/**
 * Liên kết tài khoản XenMeta với Telegram của bot shop (dùng ở trang Hồ sơ). Shop chưa bật/chưa cấu hình
 * thì không hiện gì.
 */
export function TelegramLinkPanel({ wrap = (c) => c }: { wrap?: (content: ReactNode) => ReactNode }) {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const [confirm, confirmUi] = useConfirm()
  const [pending, setPending] = useState<LinkStart | null>(null)
  const { data, isError, refetch, isFetching } = useQuery({ queryKey: linkKey, queryFn: shopApi.accountLink, retry: false })
  const start = useShopMutation(shopApi.startAccountLink, {
    onSuccess: (r) => {
      setPending(r)
      if (r.url) window.open(r.url, '_blank', 'noopener')
    },
  })
  const remove = useShopMutation(shopApi.removeAccountLink, {
    invalidate: [linkKey],
    success: t('shop.link.unlinked'),
    onSuccess: () => setPending(null),
  })
  if (isError || !data) return null

  if (data.linked && data.telegram) {
    const tg = data.telegram
    return wrap(
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm">
          <ToneBadge tone="success">{t('shop.link.linked', { name: tg.username ? `@${tg.username}` : tg.full_name || tg.id })}</ToneBadge>
        </div>
        <Button
          variant="ghost"
          size="sm"
          className="text-destructive hover:text-destructive"
          disabled={remove.isPending}
          onClick={async () => {
            if (await confirm({ title: t('shop.link.unlinkTitle'), message: t('shop.link.unlinkMsg'), confirmText: t('shop.link.unlink'), danger: true }))
              remove.mutate(undefined)
          }}
        >
          <Unlink /> {t('shop.link.unlink')}
        </Button>
        {confirmUi}
      </div>,
    )
  }

  return wrap(
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <ToneBadge tone="muted">{t('shop.link.notLinked')}</ToneBadge>
        <Button size="sm" disabled={start.isPending} onClick={() => start.mutate(undefined)}>
          <Send /> {t('shop.link.start')}
        </Button>
      </div>
      {pending && (
        <div className="grid gap-2 rounded-xl border bg-muted/30 p-3 text-sm">
          {pending.url && (
            <Button size="sm" variant="outline" asChild className="justify-self-start">
              <a href={pending.url} target="_blank" rel="noopener noreferrer">
                <ExternalLink /> {t('shop.link.openBot')}
              </a>
            </Button>
          )}
          <div className="text-xs text-muted-foreground">{t('shop.link.manual')}</div>
          <div className="flex items-center gap-2">
            <code className="min-w-0 flex-1 truncate rounded-lg border bg-background px-2 py-1.5 font-mono text-xs">{pending.command}</code>
            <Button
              size="icon"
              variant="ghost"
              className="size-8"
              aria-label={t('shop.blog.copy')}
              onClick={() => void navigator.clipboard.writeText(pending.command).then(() => toast.success(t('shop.link.copied')))}
            >
              <Copy />
            </Button>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
            <span>{t('shop.link.expires', { time: dateTime(pending.expires_at, i18n.language) })}</span>
            <Button size="sm" variant="ghost" disabled={isFetching} onClick={() => void refetch().then(() => qc.invalidateQueries({ queryKey: linkKey }))}>
              {t('shop.link.check')}
            </Button>
          </div>
        </div>
      )}
    </div>,
  )
}
