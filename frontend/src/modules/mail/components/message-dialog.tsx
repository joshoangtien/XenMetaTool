import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Copy, Loader2, ShieldCheck, Star } from 'lucide-react'
import { copyText } from '@/core/platform'
import { dateTime } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { emailDocument } from '../lib'
import type { MailMessage, MailMessageDetail } from '../types'

type Props = {
  message: MailMessage | null
  load: (m: MailMessage) => Promise<MailMessageDetail>
  queryKey: readonly unknown[]
  onClose: () => void
  onToggleStar?: (m: MailMessage) => void
}

/**
 * Untrusted HTML is rendered in an iframe with an empty sandbox (no scripts, no same-origin, no forms,
 * no top navigation) plus a CSP that blocks all remote loads — it can't touch the app or track the reader.
 */
export function MessageDialog({ message, load, queryKey, onClose, onToggleStar }: Props) {
  const { t, i18n } = useTranslation()
  const detail = useQuery({ queryKey: [...queryKey, message?.id], queryFn: () => load(message!), enabled: !!message, staleTime: Infinity })
  const m = detail.data ?? message

  const copyCode = async (code: string) => {
    await copyText(code)
    toast.success(t('mail.copied'))
  }

  return (
    <Dialog open={!!message} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="flex max-h-[90vh] flex-col gap-3 rounded-2xl sm:max-w-3xl">
        {m && (
          <>
            <DialogHeader className="pr-8">
              <DialogTitle className="text-base leading-snug">{m.subject || '—'}</DialogTitle>
              <DialogDescription className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                <span>
                  {t('mail.from')}: <span className="font-medium text-foreground">{m.sender}</span>
                </span>
                <span>{dateTime(m.received_at, i18n.language)}</span>
              </DialogDescription>
            </DialogHeader>
            <div className="flex flex-wrap items-center gap-2">
              {m.code && (
                <Button size="sm" variant="outline" className="border-primary/30 bg-primary/10 font-mono text-primary" onClick={() => void copyCode(m.code!)}>
                  {t('mail.code')}: {m.code} <Copy />
                </Button>
              )}
              {onToggleStar && (
                <Button size="sm" variant="ghost" onClick={() => onToggleStar(m)}>
                  <Star className={cn(m.starred && 'fill-warning text-warning')} /> {m.starred ? t('mail.unstar') : t('mail.star')}
                </Button>
              )}
              <span className="ml-auto flex items-center gap-1 text-[11px] text-muted-foreground">
                <ShieldCheck className="size-3.5" /> {t('mail.remoteBlocked')}
              </span>
            </div>
            <div className="min-h-[360px] flex-1 overflow-hidden rounded-xl border bg-white">
              {detail.isPending ? (
                <div className="grid h-[360px] place-items-center">
                  <Loader2 className="size-5 animate-spin text-muted-foreground" />
                </div>
              ) : detail.data?.body ? (
                <iframe title={m.subject || 'email'} sandbox="" referrerPolicy="no-referrer" srcDoc={emailDocument(detail.data.body)} className="h-[60vh] w-full" />
              ) : (
                <div className="p-4 text-sm text-zinc-700">
                  <p className="mb-2 text-xs text-zinc-500">{t('mail.noBody')}</p>
                  <p className="whitespace-pre-wrap">{m.excerpt}</p>
                </div>
              )}
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
