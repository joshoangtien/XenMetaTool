import { useCallback, useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { item, PageHeader } from '@/shared/components'
import { cn } from '@/shared/lib/utils'
import { mailApi, mailKeys } from './api'
import { AddressCard } from './components/address-card'
import { CustomDialog, HistoryDialog, ShareDialog } from './components/dialogs'
import { Inbox } from './components/inbox'
import { MessageView } from './components/message-view'
import { AutoCard, DomainCard } from './components/side-cards'
import { useCreateMailbox, useDomains, useInterval, useMailboxes, useMessages, useRefreshMailbox, useToggleStar, useUpdateMailbox } from './hooks'
import { isShortcut } from './lib'
import type { MailMessage } from './types'

const KEEP_WATCHING_SECONDS = 240 // the server polls a mailbox for 10 min after it was last looked at

export default function MailPage() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const boxes = useMailboxes()
  const domains = useDomains()
  const [currentId, setCurrentId] = useState<string | null>(null)
  const current = boxes.data?.find((b) => b.id === currentId) ?? boxes.data?.[0] ?? null
  const messages = useMessages(current?.id ?? null)
  const create = useCreateMailbox((box) => setCurrentId(box.id))
  const refresh = useRefreshMailbox()
  const update = useUpdateMailbox()
  const star = useToggleStar(current?.id ?? null)
  const [auto, setAuto] = useState(false)
  const [seconds, setSeconds] = useState(30)
  const [dialog, setDialog] = useState<'share' | 'custom' | 'history' | null>(null)
  const [reading, setReading] = useState<{ boxId: string; message: MailMessage } | null>(null)
  // switching to another address leaves the message that was being read
  const open = reading && reading.boxId === current?.id ? reading.message : null
  const closeMessage = useCallback(() => setReading(null), [])
  const domain = current?.domain ?? domains.data?.[0] ?? ''

  // first visit: generate an address right away
  const generated = useRef(false)
  useEffect(() => {
    if (boxes.data?.length === 0 && domains.data?.length && !generated.current) {
      generated.current = true
      create.mutate({ domain: domains.data[0] })
    }
  }, [boxes.data, domains.data, create])

  // tell the server someone is looking (starts its poller for this mailbox; new mail arrives over realtime)
  const currentKey = current?.id
  useEffect(() => {
    if (currentKey) void mailApi.get(currentKey).catch(() => {})
  }, [currentKey])
  useInterval(!!currentKey, KEEP_WATCHING_SECONDS, () => currentKey && void mailApi.get(currentKey).catch(() => {}))
  useInterval(auto && !!currentKey, seconds, () => currentKey && refresh.mutate({ id: currentKey, silent: true }))

  const doRefresh = () => current && refresh.mutate({ id: current.id })
  const doNew = () => domain && create.mutate({ domain })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isShortcut(e, 'r')) {
        e.preventDefault()
        doRefresh()
      } else if (isShortcut(e, 'n')) {
        e.preventDefault()
        doNew()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const openMessage = (m: MailMessage) => current && setReading({ boxId: current.id, message: m })
  const loadMessage = async (m: MailMessage) => {
    const detail = await mailApi.message(current!.id, m.id)
    if (!m.read) {
      void qc.invalidateQueries({ queryKey: mailKeys.messages(current!.id) })
      void qc.invalidateQueries({ queryKey: mailKeys.boxes })
    }
    return detail
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {open && current && (
        <MessageView
          key={open.id}
          message={open}
          load={loadMessage}
          queryKey={['mail', 'message', current.id]}
          to={current.address}
          onBack={closeMessage}
          onToggleStar={(m) => {
            star.mutate(m)
            setReading({ boxId: current.id, message: { ...m, starred: !m.starred } })
            void qc.invalidateQueries({ queryKey: ['mail', 'message', current.id] })
          }}
        />
      )}
      {/* stays mounted while reading so the inbox keeps its filter and search */}
      <div className={cn('flex min-h-0 flex-1 flex-col', open && 'hidden')}>
        <PageHeader title={t('mail.title')} description={t('mail.subtitle')} />
        <div className="grid gap-4 lg:grid-cols-3">
          <motion.div variants={item} className="min-w-0 lg:col-span-2">
            <AddressCard
              box={current}
              creating={create.isPending || (boxes.isPending && !current)}
              refreshing={refresh.isPending}
              onRefresh={doRefresh}
              owner={{
                onNew: doNew,
                onNote: (note) => current && update.mutate({ id: current.id, note }),
                onQr: () => setDialog('share'),
                onShare: () => setDialog('share'),
                onCustom: () => setDialog('custom'),
                onHistory: () => setDialog('history'),
              }}
            />
          </motion.div>
          <motion.div variants={item} className="grid min-w-0 gap-4">
            <DomainCard domains={domains.data ?? []} value={domain} disabled={!current} onChange={(d) => current && update.mutate({ id: current.id, domain: d })} />
            <AutoCard enabled={auto} seconds={seconds} onEnabled={setAuto} onSeconds={setSeconds} />
          </motion.div>
        </div>

        <motion.div variants={item} className="mt-4 flex min-h-0 flex-1 flex-col rounded-2xl border bg-card shadow-soft">
          <Inbox key={current?.id} messages={messages.data ?? []} loading={!!current && messages.isPending} onOpen={openMessage} onToggleStar={(m) => star.mutate(m)} />
        </motion.div>
      </div>

      <ShareDialog box={dialog === 'share' ? current : null} onClose={() => setDialog(null)} />
      {dialog === 'custom' && (
        <CustomDialog
          open
          domains={domains.data ?? []}
          domain={domain}
          pending={create.isPending}
          onClose={() => setDialog(null)}
          onCreate={(local_part, d) => create.mutate({ local_part, domain: d }, { onSuccess: () => setDialog(null) })}
        />
      )}
      <HistoryDialog
        open={dialog === 'history'}
        boxes={boxes.data ?? []}
        currentId={current?.id ?? null}
        onSelect={(id) => {
          setCurrentId(id)
          setDialog(null)
        }}
        onClose={() => setDialog(null)}
      />
    </div>
  )
}
