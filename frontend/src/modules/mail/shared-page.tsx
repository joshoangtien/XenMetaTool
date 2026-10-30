import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Eye, Hexagon, LinkIcon } from 'lucide-react'
import { useSession } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { LanguageSwitcher } from '@/shared/components/language-switcher'
import { ThemeSwitcher } from '@/shared/components/theme-switcher'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { cn } from '@/shared/lib/utils'
import { mailKeys, sharedApi } from './api'
import { AddressCard } from './components/address-card'
import { Inbox } from './components/inbox'
import { MessageView } from './components/message-view'
import { AutoCard } from './components/side-cards'
import { isShortcut } from './lib'
import type { MailMessage } from './types'

/** Guest view of a shared inbox: read-only, reached with `#/shared?k=<key>`. No account needed. */
export default function SharedInboxPage() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const [params] = useSearchParams()
  const key = params.get('k') ?? ''
  const api = useMemo(() => sharedApi(key), [key])
  const signedIn = useSession().status === 'authenticated'
  const [auto, setAuto] = useState(true) // guests have no realtime stream, so poll by default
  const [seconds, setSeconds] = useState(30)
  const [open, setOpen] = useState<MailMessage | null>(null)
  const closeMessage = useCallback(() => setOpen(null), [])

  const box = useQuery({ queryKey: mailKeys.shared(key), queryFn: api.get, enabled: !!key, retry: false })
  const messages = useQuery({
    queryKey: [...mailKeys.shared(key), 'messages'],
    queryFn: api.messages,
    enabled: box.isSuccess,
    refetchInterval: auto ? seconds * 1000 : false,
  })
  const refresh = useMutation({
    mutationFn: (_silent: boolean) => api.refresh(),
    onSuccess: (r, silent) => {
      // the server poller may have stored mail already (added = 0) — compare totals instead
      const before = qc.getQueryData<{ total: number }>(mailKeys.shared(key))?.total ?? r.total
      const fresh = Math.max(r.added, r.total - before)
      qc.setQueryData(mailKeys.shared(key), r)
      void qc.invalidateQueries({ queryKey: [...mailKeys.shared(key), 'messages'] })
      if (!silent) toast(fresh ? t('mail.newMail', { count: fresh }) : t('mail.noNew'))
    },
    onError: (e) => toast.error(describeError(e)),
  })
  // poll the provider (server-throttled) on the same cadence as the list
  useEffect(() => {
    if (!auto || !box.isSuccess) return
    const id = setInterval(() => refresh.mutate(true), seconds * 1000)
    return () => clearInterval(id)
  }, [auto, seconds, box.isSuccess, refresh])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isShortcut(e, 'r') && box.isSuccess) {
        e.preventDefault()
        refresh.mutate(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [box.isSuccess, refresh])

  const invalid = !key || box.isError

  return (
    <div className="relative min-h-screen">
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-aurora" />
      <header className="relative flex h-16 items-center gap-3 border-b bg-background/70 px-4 backdrop-blur-xl sm:px-6">
        <span className="grid size-9 place-items-center rounded-xl bg-linear-to-br from-primary to-fuchsia-500 text-white shadow-lg shadow-primary/30">
          <Hexagon className="size-[18px]" strokeWidth={2.5} />
        </span>
        <div className="min-w-0 leading-tight">
          <div className="truncate text-sm font-semibold">{t('mail.guest.title')}</div>
          <Badge variant="outline" className="mt-0.5 gap-1 text-[10px] text-muted-foreground">
            <Eye /> {t('mail.guest.readonly')}
          </Badge>
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          <ThemeSwitcher className="hidden sm:inline-flex" />
          <LanguageSwitcher />
          {!signedIn && (
            <Button asChild variant="outline" size="sm">
              <Link to="/login">{t('mail.guest.signIn')}</Link>
            </Button>
          )}
        </div>
      </header>

      <main className="relative mx-auto flex w-full max-w-6xl flex-col gap-4 p-4 sm:p-6">
        {invalid ? (
          <div role="alert" className="mx-auto mt-16 flex max-w-sm flex-col items-center gap-3 text-center">
            <LinkIcon className="size-10 text-destructive" />
            <div className="font-medium">{t('mail.guest.invalid')}</div>
            <p className="text-sm text-muted-foreground">{t('mail.guest.invalidHint')}</p>
          </div>
        ) : (
          <>
            {open && <MessageView key={open.id} message={open} load={(m) => api.message(m.id)} queryKey={[...mailKeys.shared(key), 'message']} to={box.data?.address} onBack={closeMessage} />}
            {/* stays mounted while reading so the inbox keeps its filter and search */}
            <div className={cn('grid gap-4 lg:grid-cols-3', open && 'hidden')}>
              <div className="min-w-0 lg:col-span-2">
                <AddressCard label={t('mail.address')} box={box.data ?? null} creating={box.isPending} refreshing={refresh.isPending} onRefresh={() => refresh.mutate(false)} />
              </div>
              <AutoCard enabled={auto} seconds={seconds} onEnabled={setAuto} onSeconds={setSeconds} />
            </div>
            <div className={cn('flex min-h-0 flex-col rounded-2xl border bg-card shadow-soft', open && 'hidden')}>
              <Inbox guest messages={messages.data ?? []} loading={box.isPending || messages.isPending} onOpen={setOpen} />
            </div>
          </>
        )}
      </main>
    </div>
  )
}
