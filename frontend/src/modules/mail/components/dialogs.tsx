import { useMemo, useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { renderSVG } from 'uqr'
import { Ban, Check, Copy, Link2, Loader2, RefreshCw, Trash2 } from 'lucide-react'
import { copyText } from '@/core/platform'
import { relativeTime } from '@/shared/lib/format'
import { useNow } from '@/shared/hooks/use-now'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { ValueSourceField } from '@/shared/components/value-source-field'
import { resolveForSubmit, type ValueSource } from '@/shared/lib/value-source'
import { mailApi, mailKeys } from '../api'
import { onMailError } from '../hooks'
import type { Mailbox } from '../types'

const LOCAL_OK = /^[a-z0-9][a-z0-9._-]{0,62}$/i

function toLocalPart(src: ValueSource): string {
  return resolveForSubmit(src)
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, '')
    .replace(/^[._-]+/, '')
    .slice(0, 63)
}

/** Guest link + QR. Creating the link is explicit; it can be rotated or turned off. */
export function ShareDialog({ box, onClose }: { box: Mailbox | null; onClose: () => void }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const url = box?.share_url ?? null
  const qr = useMemo(() => (url ? `data:image/svg+xml,${encodeURIComponent(renderSVG(url, { ecc: 'M', border: 1 }))}` : null), [url])

  const patch = (share_url: string | null) =>
    qc.setQueryData<Mailbox[]>(mailKeys.boxes, (list) => list?.map((b) => (b.id === box?.id ? { ...b, share_url } : b)))
  const share = useMutation({ mutationFn: () => mailApi.share(box!.id), onSuccess: (r) => patch(r.share_url), onError: onMailError })
  const unshare = useMutation({
    mutationFn: () => mailApi.unshare(box!.id),
    onSuccess: () => {
      patch(null)
      toast(t('mail.linkDisabled'))
    },
    onError: onMailError,
  })
  const copy = async () => {
    await copyText(url!)
    toast.success(t('mail.copied'))
  }

  return (
    <Dialog open={!!box} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t('mail.qrTitle')}</DialogTitle>
          <DialogDescription>{t('mail.qrDesc')}</DialogDescription>
        </DialogHeader>
        {url ? (
          <div className="grid gap-4">
            <div className="mx-auto grid size-60 place-items-center rounded-xl border bg-white p-2">
              {qr && <img src={qr} alt={box?.address} className="size-full" />}
            </div>
            <div className="flex gap-2">
              <Input readOnly value={url} className="rounded-xl font-mono text-xs" aria-label={t('mail.copyLink')} onFocus={(e) => e.target.select()} />
              <Button variant="outline" onClick={() => void copy()} aria-label={t('mail.copyLink')}>
                <Copy />
              </Button>
            </div>
            <DialogFooter className="sm:justify-between">
              <Button variant="ghost" className="text-destructive hover:bg-destructive/10 hover:text-destructive" onClick={() => unshare.mutate()} disabled={unshare.isPending}>
                <Ban /> {t('mail.disable')}
              </Button>
              <Button variant="outline" title={t('mail.rotateHint')} onClick={() => share.mutate()} disabled={share.isPending}>
                <RefreshCw /> {t('mail.rotate')}
              </Button>
            </DialogFooter>
          </div>
        ) : (
          <Button onClick={() => share.mutate()} disabled={share.isPending} className="rounded-xl">
            {share.isPending ? <Loader2 className="animate-spin" /> : <Link2 />} {t('mail.makeLink')}
          </Button>
        )}
      </DialogContent>
    </Dialog>
  )
}

export function CustomDialog({
  open,
  domains,
  domain,
  pending,
  onClose,
  onCreate,
}: {
  open: boolean
  domains: string[]
  domain: string
  pending: boolean
  onClose: () => void
  onCreate: (local: string, domain: string) => void
}) {
  const { t } = useTranslation()
  const [local, setLocal] = useState<ValueSource>('')
  const [d, setD] = useState(domain)
  const randomMode = typeof local === 'object' && local !== null && local.mode === 'random'
  const resolved = randomMode ? '' : toLocalPart(local)
  const valid = randomMode || LOCAL_OK.test(resolved)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const part = toLocalPart(local)
    if (!LOCAL_OK.test(part)) return
    onCreate(part, d)
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t('mail.customTitle')}</DialogTitle>
            <DialogDescription>{t('mail.customDesc')}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-2">
            <Label htmlFor="mail-local">{t('mail.localPart')}</Label>
            <ValueSourceField id="mail-local" value={local} onChange={setLocal} placeholder="my.name" />
            <div className="flex items-center gap-2">
              <Input readOnly value={resolved || '…'} className="rounded-xl font-mono text-xs" aria-invalid={!!resolved && !valid} />
              <span className="text-muted-foreground">@</span>
              <Select value={d} onValueChange={setD}>
                <SelectTrigger className="w-48 rounded-xl font-mono text-xs" aria-label={t('mail.domain')}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {domains.map((x) => (
                    <SelectItem key={x} value={x} className="font-mono">
                      {x}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t('mail.cancel')}
            </Button>
            <Button type="submit" disabled={!valid || pending}>
              {pending && <Loader2 className="animate-spin" />} {t('mail.create')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function HistoryDialog({
  open,
  boxes,
  currentId,
  onSelect,
  onClose,
}: {
  open: boolean
  boxes: Mailbox[]
  currentId: string | null
  onSelect: (id: string) => void
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const now = useNow()
  const remove = useMutation({
    mutationFn: (b: Mailbox) => mailApi.remove(b.id),
    onSuccess: (_, b) => {
      qc.setQueryData<Mailbox[]>(mailKeys.boxes, (list) => list?.filter((x) => x.id !== b.id))
      toast(t('mail.deleted'))
    },
    onError: onMailError,
  })
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[85vh] overflow-y-auto rounded-2xl sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('mail.history')}</DialogTitle>
        </DialogHeader>
        <ul className="divide-y">
          {boxes.map((b) => (
            <li key={b.id} className="flex items-center gap-3 py-3">
              <button
                type="button"
                onClick={() => onSelect(b.id)}
                className={cn('min-w-0 flex-1 rounded-lg px-2 py-1 text-left outline-none hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring')}
              >
                <div className="flex items-center gap-2 truncate font-mono text-sm font-medium">
                  {b.address}
                  {b.id === currentId && (
                    <Badge variant="outline" className="border-success/25 bg-success/10 font-sans text-[10px] text-success">
                      <Check /> {t('mail.current')}
                    </Badge>
                  )}
                </div>
                <div className="truncate text-xs text-muted-foreground">
                  {[b.note, `${b.total} · ${b.unread}`, relativeTime(b.created_at, i18n.language, now)].filter(Boolean).join(' · ')}
                </div>
              </button>
              <Button
                variant="ghost"
                size="icon-sm"
                className="text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                aria-label={t('mail.delete')}
                onClick={() => window.confirm(t('mail.deleteConfirm', { address: b.address })) && remove.mutate(b)}
              >
                <Trash2 />
              </Button>
            </li>
          ))}
        </ul>
      </DialogContent>
    </Dialog>
  )
}
