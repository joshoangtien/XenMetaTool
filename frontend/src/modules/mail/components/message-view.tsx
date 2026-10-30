import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, Check, Copy, KeyRound, Loader2, ShieldCheck, Star } from 'lucide-react'
import { dateTime, relativeTime } from '@/shared/lib/format'
import { useNow } from '@/shared/hooks/use-now'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/components/ui/button'
import { copyWithToast, emailDocument, isShortcut, parseSender } from '../lib'
import type { MailMessage, MailMessageDetail } from '../types'

type Props = {
  message: MailMessage
  load: (m: MailMessage) => Promise<MailMessageDetail>
  queryKey: readonly unknown[]
  /** the mailbox address, shown as the recipient */
  to?: string
  onBack: () => void
  onToggleStar?: (m: MailMessage) => void
}

function CodeBanner({ code }: { code: string }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)

  const copy = async () => {
    await copyWithToast(code, t('mail.copied'))
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className="mx-4 mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/25 bg-primary/8 px-4 py-3 sm:mx-6">
      <div className="min-w-0">
        <div className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
          <KeyRound className="size-3.5 text-primary" /> {t('mail.verificationCode')}
        </div>
        <div className="mt-0.5 font-mono text-3xl font-semibold tracking-widest text-foreground select-all">{code}</div>
      </div>
      <Button onClick={() => void copy()} className="rounded-full">
        {copied ? <Check /> : <Copy />} {copied ? t('mail.copied') : t('mail.copyCode')}
      </Button>
    </div>
  )
}

/**
 * Reading pane that replaces the list, like opening a conversation in Gmail. Untrusted HTML is rendered in an
 * iframe with an empty sandbox (no scripts, no same-origin, no forms, no top navigation) plus a CSP that blocks
 * all remote loads — it can't touch the app or track the reader.
 */
export function MessageView({ message, load, queryKey, to, onBack, onToggleStar }: Props) {
  const { t, i18n } = useTranslation()
  const now = useNow()
  const detail = useQuery({ queryKey: [...queryKey, message.id], queryFn: () => load(message), staleTime: Infinity })
  // `message` carries the optimistic star; the loaded detail may be older
  const m = detail.data ? { ...detail.data, starred: message.starred } : message
  const sender = parseSender(m.sender)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isShortcut(e, 'escape')) onBack()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onBack])

  return (
    <motion.article
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      className="flex h-[calc(100dvh-7rem)] min-h-[520px] flex-col overflow-hidden rounded-2xl border bg-card shadow-soft"
    >
      <div className="flex shrink-0 items-center gap-1 border-b px-2 py-1.5 sm:px-4">
        <Button variant="ghost" size="sm" onClick={onBack} className="text-muted-foreground">
          <ArrowLeft /> {t('mail.back')}
        </Button>
        {onToggleStar && (
          <Button variant="ghost" size="icon-sm" className="ml-auto" aria-label={m.starred ? t('mail.unstar') : t('mail.star')} onClick={() => onToggleStar(m)}>
            <Star className={cn(m.starred && 'fill-warning text-warning')} />
          </Button>
        )}
      </div>

      <h2 className="shrink-0 px-4 pt-4 pb-3 text-xl leading-snug sm:px-6">{m.subject || '—'}</h2>

      <div className="flex shrink-0 flex-wrap items-start gap-x-3 gap-y-1 px-4 pb-4 sm:px-6">
        <div aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-primary/15 text-sm font-semibold text-primary uppercase">
          {sender.name.match(/[\p{L}\p{N}]/u)?.[0] ?? '?'}
        </div>
        <div className="min-w-0 flex-1 basis-48 text-sm">
          <div className="truncate">
            <span className="font-semibold">{sender.name || '—'}</span>
            {sender.email && <span className="ml-1.5 text-xs text-muted-foreground">&lt;{sender.email}&gt;</span>}
          </div>
          {to && (
            <div className="truncate text-xs text-muted-foreground">
              {t('mail.to')} {to}
            </div>
          )}
        </div>
        <div className="text-xs whitespace-nowrap text-muted-foreground">
          {dateTime(m.received_at, i18n.language)} ({relativeTime(m.received_at, i18n.language, now) ?? t('accounts.justNow')})
        </div>
      </div>

      {m.code && <CodeBanner code={m.code} />}

      <div className="flex shrink-0 items-center gap-1.5 border-t bg-muted/40 px-4 py-1.5 text-[11px] text-muted-foreground sm:px-6">
        <ShieldCheck className="size-3.5 shrink-0" /> {t('mail.remoteBlocked')}
      </div>
      <div className="min-h-0 flex-1 bg-white">
        {detail.isPending ? (
          <div className="grid h-full place-items-center">
            <Loader2 className="size-5 animate-spin text-zinc-400" />
          </div>
        ) : detail.data?.body ? (
          <iframe title={m.subject || 'email'} sandbox="" referrerPolicy="no-referrer" srcDoc={emailDocument(detail.data.body)} className="size-full" />
        ) : (
          <div className="h-full overflow-auto p-6 text-sm text-zinc-700">
            <p className="mb-2 text-xs text-zinc-500">{t('mail.noBody')}</p>
            <p className="whitespace-pre-wrap">{m.excerpt}</p>
          </div>
        )}
      </div>
    </motion.article>
  )
}
