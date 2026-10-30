import { useMemo, useState } from 'react'
import { Trans, useTranslation } from 'react-i18next'
import { Inbox as InboxIcon, KeyRound, Search, Star } from 'lucide-react'
import { relativeTime } from '@/shared/lib/format'
import { useNow } from '@/shared/hooks/use-now'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Kbd } from '@/shared/components/ui/kbd'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { filterCounts, filterMessages } from '../lib'
import type { MailFilter, MailMessage } from '../types'

const FILTERS: { key: MailFilter; icon?: typeof Star }[] = [{ key: 'all', icon: InboxIcon }, { key: 'unread' }, { key: 'starred', icon: Star }, { key: 'verification', icon: KeyRound }]

type Props = {
  messages: MailMessage[]
  loading: boolean
  onOpen: (m: MailMessage) => void
  onToggleStar?: (m: MailMessage) => void
  guest?: boolean
}

/** Message list with filters and search — shared by the owner screen and the guest view. */
export function Inbox({ messages, loading, onOpen, onToggleStar, guest }: Props) {
  const { t, i18n } = useTranslation()
  const now = useNow()
  const [filter, setFilter] = useState<MailFilter>('all')
  const [q, setQ] = useState('')
  const counts = useMemo(() => filterCounts(messages), [messages])
  const rows = useMemo(() => filterMessages(messages, filter, q), [messages, filter, q])

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-5">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          {t('mail.inbox')}
          <span className="rounded-md bg-muted px-1.5 text-xs text-muted-foreground tabular-nums">{messages.length}</span>
        </h2>
        <div className="relative w-full sm:w-80">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('mail.search')} aria-label={t('mail.search')} className="h-9 rounded-xl pl-9" />
        </div>
      </div>

      <div className="flex flex-wrap gap-2 px-5 py-3" role="tablist">
        {FILTERS.map(({ key, icon: Icon }) => (
          <button
            key={key}
            role="tab"
            aria-selected={filter === key}
            onClick={() => setFilter(key)}
            className={cn(
              'flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring',
              filter === key ? 'border-foreground bg-foreground text-background' : 'text-muted-foreground hover:text-foreground',
            )}
          >
            {Icon ? <Icon className="size-3.5" /> : <span className="size-2 rounded-full border-2 border-current" />}
            {t(`mail.filter.${key}`)}
            <span className={cn('rounded px-1 text-[10px] tabular-nums', filter === key ? 'bg-background/20' : 'bg-muted')}>{counts[key]}</span>
          </button>
        ))}
      </div>

      <div className="mx-5 mb-5 min-h-[320px] flex-1 overflow-hidden rounded-xl border">
        {loading ? (
          <div className="space-y-2 p-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full rounded-lg" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="flex h-full min-h-[320px] flex-col items-center justify-center gap-3 px-6 text-center">
            <div className="relative grid size-12 place-items-center rounded-2xl border bg-muted/50">
              <InboxIcon className="size-5 text-muted-foreground" />
              <span className="absolute -top-1 -right-1 size-2.5 animate-pulse rounded-full bg-primary" />
            </div>
            <div className="text-sm font-medium">{messages.length ? t('mail.noMatch') : t('mail.empty')}</div>
            {!messages.length && <div className="max-w-xs text-xs text-muted-foreground">{t('mail.emptyHint')}</div>}
            <div className="mt-1 flex items-center gap-1 rounded-full bg-muted/60 px-3 py-1.5 text-[11px] text-muted-foreground">
              <Trans i18nKey={guest ? 'mail.shortcutsGuest' : 'mail.shortcuts'} components={{ r: <Kbd>R</Kbd>, n: <Kbd>N</Kbd> }} />
            </div>
          </div>
        ) : (
          <Table>
            <TableHeader className="bg-muted/40">
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-24 pl-4 text-[11px] tracking-wider uppercase">{t('mail.colId')}</TableHead>
                <TableHead className="text-[11px] tracking-wider uppercase">{t('mail.colFrom')}</TableHead>
                <TableHead className="text-[11px] tracking-wider uppercase">{t('mail.colSubject')}</TableHead>
                <TableHead className="pr-4 text-right text-[11px] tracking-wider uppercase">{t('mail.colDate')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((m) => (
                <TableRow key={m.id} onClick={() => onOpen(m)} className={cn('cursor-pointer', !m.read && 'bg-primary/5 font-medium')}>
                  <TableCell className="pl-4 font-mono text-xs text-muted-foreground">
                    <div className="flex items-center gap-1.5">
                      {onToggleStar ? (
                        <Button
                          variant="ghost"
                          size="icon-xs"
                          aria-label={m.starred ? t('mail.unstar') : t('mail.star')}
                          onClick={(e) => {
                            e.stopPropagation()
                            onToggleStar(m)
                          }}
                        >
                          <Star className={cn('size-3.5', m.starred && 'fill-warning text-warning')} />
                        </Button>
                      ) : (
                        m.starred && <Star className="size-3.5 fill-warning text-warning" />
                      )}
                      {m.provider_id}
                    </div>
                  </TableCell>
                  <TableCell className="max-w-48 truncate" title={m.sender}>
                    {m.sender}
                  </TableCell>
                  <TableCell className="max-w-96">
                    <div className="flex items-center gap-2">
                      {m.code && (
                        <Badge variant="outline" className="shrink-0 border-primary/30 bg-primary/10 font-mono text-[11px] text-primary">
                          {m.code}
                        </Badge>
                      )}
                      <span className="truncate">{m.subject || '—'}</span>
                    </div>
                    {m.excerpt && <div className="truncate text-xs font-normal text-muted-foreground">{m.excerpt}</div>}
                  </TableCell>
                  <TableCell className="pr-4 text-right text-xs whitespace-nowrap text-muted-foreground tabular-nums">
                    {relativeTime(m.received_at, i18n.language, now) ?? t('accounts.justNow')}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </div>
    </div>
  )
}
