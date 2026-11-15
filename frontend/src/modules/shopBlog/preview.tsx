import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Monitor, Smartphone } from 'lucide-react'
import { describeError } from '@/core/i18n/errors'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/shared/components/ui/dialog'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { FilterTabs, shopApi, type Post } from '@/modules/shop'
import { cn } from '@/shared/lib/utils'

/**
 * Xem trước bài (kể cả riêng tư): lấy HTML bằng token rồi hiện trong iframe srcdoc có sandbox
 * (không chạy script, link mở tab mới) — trang thật /blog/... vẫn do backend phục vụ.
 */
export function PreviewPanel({ post, onClose }: { post: Post; onClose: () => void }) {
  const { t } = useTranslation()
  const [html, setHtml] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [device, setDevice] = useState<'desktop' | 'phone'>('desktop')
  useEffect(() => {
    let alive = true
    shopApi
      .previewHtml(post.id)
      .then((h) => alive && setHtml(h.replace('<head>', '<head><base target="_blank">')))
      .catch((e: unknown) => alive && setError(describeError(e)))
    return () => {
      alive = false
    }
  }, [post.id])

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="flex h-[calc(100dvh-2rem)] max-w-[calc(100vw-2rem)] flex-col gap-0 overflow-hidden rounded-2xl p-0 sm:max-w-[calc(100vw-2rem)]">
        <div className="flex shrink-0 flex-wrap items-center gap-3 border-b px-4 py-3 pr-12">
          <DialogTitle className="text-base">{t('shop.blog.preview')}</DialogTitle>
          <FilterTabs
            value={device}
            onChange={setDevice}
            options={[
              { value: 'desktop', label: <><Monitor /> {t('shop.blog.desktop')}</> },
              { value: 'phone', label: <><Smartphone /> {t('shop.blog.phone')}</> },
            ]}
          />
          <DialogDescription className="text-xs">
            {post.is_public ? t('shop.blog.previewPublic') : t('shop.blog.previewPrivate')}
            {post.has_password ? t('shop.blog.previewPassword') : ''}
          </DialogDescription>
        </div>
        <div className={cn('min-h-0 flex-1 overflow-auto bg-muted/40', device === 'phone' && 'p-4')}>
          {error ? (
            <p className="p-6 text-sm text-destructive">{error}</p>
          ) : html === null ? (
            <Skeleton className="m-6 h-96 rounded-xl" />
          ) : (
            <iframe
              title={t('shop.blog.preview')}
              srcDoc={html}
              sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox"
              className={cn('block h-full border-0 bg-white', device === 'phone' ? 'mx-auto w-[390px] rounded-2xl border shadow-lg' : 'w-full')}
            />
          )}
        </div>
        <div className="flex shrink-0 justify-end border-t px-4 py-3">
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
