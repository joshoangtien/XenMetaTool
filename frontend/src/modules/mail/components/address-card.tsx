import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { ArrowRight, AtSign, Clock, Copy, History, Loader2, Pencil, Plus, QrCode, RefreshCw, UserRoundPlus } from 'lucide-react'
import { useNow } from '@/shared/hooks/use-now'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'
import { copyWithToast, elapsed } from '../lib'
import type { Mailbox } from '../types'

export function IconAction({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button variant="outline" size="icon" className="size-10 rounded-full bg-card/60" aria-label={label} onClick={onClick}>
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

export function Timer({ since }: { since: string }) {
  const now = useNow(1000)
  return (
    <span className="flex items-center gap-1.5 rounded-full bg-muted/70 px-2.5 py-1 font-mono text-xs text-muted-foreground tabular-nums">
      <Clock className="size-3.5" />
      {elapsed(since, now)}
    </span>
  )
}

type Props = {
  box: Mailbox | null
  /** heading; defaults to "Your address" */
  label?: string
  creating: boolean
  refreshing: boolean
  /** owner-only actions; omitted in the guest view */
  owner?: {
    onNew: () => void
    onNote: (note: string) => void
    onQr: () => void
    onCustom: () => void
    onHistory: () => void
    onShare: () => void
  }
  onRefresh: () => void
}

export function AddressCard({ box, label, creating, refreshing, owner, onRefresh }: Props) {
  const { t } = useTranslation()
  const [editing, setEditing] = useState(false)
  const [note, setNote] = useState('')
  const noteRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (editing) noteRef.current?.focus()
  }, [editing])

  const startNote = () => {
    setNote(box?.note ?? '')
    setEditing(true)
  }
  const saveNote = () => {
    setEditing(false)
    if (owner && note.trim() !== (box?.note ?? '')) owner.onNote(note.trim())
  }

  return (
    <div className="relative flex h-full min-w-0 flex-col gap-4 overflow-clip rounded-2xl border bg-card p-5 shadow-soft">
      <div aria-hidden className="pointer-events-none absolute -top-24 -right-16 size-64 rounded-full bg-primary/15 blur-3xl" />
      <div className="relative flex items-center justify-between gap-3">
        <span className="flex items-center gap-2 text-[11px] font-medium tracking-[0.15em] text-muted-foreground uppercase">
          <AtSign className="size-3.5" /> {label ?? t('mail.yourAddress')}
        </span>
        {box && <Timer since={box.created_at} />}
      </div>

      <div className="relative min-h-10 min-w-0">
        {box && !creating ? (
          <button
            type="button"
            onClick={() => void copyWithToast(box.address, t('mail.copied'))}
            title={t('mail.copy')}
            className="block max-w-full truncate text-left font-mono text-lg font-semibold tracking-tight outline-none hover:text-primary focus-visible:ring-2 focus-visible:ring-ring sm:text-2xl"
            style={{ overflowWrap: 'anywhere' }}
          >
            {box.address}
          </button>
        ) : (
          <div className="flex items-center gap-2 text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            <Skeleton className="h-7 w-72 rounded-lg" />
            <span className="sr-only">{t('mail.creating')}</span>
          </div>
        )}
        <div className="mt-3 border-t" />
      </div>

      {owner && box && (
        <div className="relative">
          {editing ? (
            <Input
              ref={noteRef}
              value={note}
              maxLength={500}
              placeholder={t('mail.notePlaceholder')}
              onChange={(e) => setNote(e.target.value)}
              onBlur={saveNote}
              onKeyDown={(e) => {
                if (e.key === 'Enter') saveNote()
                if (e.key === 'Escape') setEditing(false)
              }}
              className="h-8 rounded-full text-xs"
              aria-label={t('mail.addNote')}
            />
          ) : box.note ? (
            <button type="button" onClick={startNote} className="max-w-full truncate rounded-full border px-3 py-1 text-xs text-muted-foreground hover:text-foreground">
              {box.note}
            </button>
          ) : (
            <button type="button" onClick={startNote} className="flex items-center gap-1 rounded-full border px-3 py-1 text-xs text-muted-foreground hover:text-foreground">
              <Plus className="size-3.5" /> {t('mail.addNote')}
            </button>
          )}
        </div>
      )}

      <div className="relative mt-auto flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {owner && (
            <Button onClick={owner.onNew} disabled={creating} className="h-10 rounded-full pr-1.5 pl-5 shadow-md shadow-primary/25">
              {t('mail.newAddress')}
              <span className="grid size-7 place-items-center rounded-full bg-primary-foreground/20">
                {creating ? <Loader2 className="size-4 animate-spin" /> : <ArrowRight className="size-4" />}
              </span>
            </Button>
          )}
          <Button variant="outline" onClick={onRefresh} disabled={!box || refreshing} className="h-10 rounded-full px-5">
            <RefreshCw className={cn(refreshing && 'animate-spin')} /> {t('mail.refresh')}
          </Button>
        </div>
        {box && (
          <div className="flex flex-wrap items-center gap-2">
            <IconAction label={t('mail.copy')} onClick={() => void copyWithToast(box.address, t('mail.copied'))}>
              <Copy />
            </IconAction>
            {owner && (
              <>
                <IconAction label={t('mail.qr')} onClick={owner.onQr}>
                  <QrCode />
                </IconAction>
                <IconAction label={t('mail.custom')} onClick={owner.onCustom}>
                  <Pencil />
                </IconAction>
                <IconAction label={t('mail.history')} onClick={owner.onHistory}>
                  <History />
                </IconAction>
                <IconAction label={t('mail.share')} onClick={owner.onShare}>
                  <UserRoundPlus />
                </IconAction>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
