import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { describeError } from '@/core/i18n/errors'
import { useRealtimeEvent } from '@/core/realtime'
import { mailApi, mailKeys } from './api'
import type { Mailbox, MailMessage } from './types'

export const onMailError = (e: unknown) => toast.error(describeError(e))

export function useMailboxes() {
  return useQuery({ queryKey: mailKeys.boxes, queryFn: mailApi.list })
}

export function useDomains() {
  return useQuery({ queryKey: mailKeys.domains, queryFn: mailApi.domains, staleTime: Infinity })
}

export function useMessages(boxId: string | null) {
  return useQuery({ queryKey: mailKeys.messages(boxId ?? ''), queryFn: () => mailApi.messages(boxId!), enabled: !!boxId })
}

/** Replace one mailbox in the cached list (keeps order). */
function usePatchBox() {
  const qc = useQueryClient()
  return (box: Mailbox) => qc.setQueryData<Mailbox[]>(mailKeys.boxes, (list) => list?.map((b) => (b.id === box.id ? { ...b, ...box } : b)))
}

export function useCreateMailbox(onCreated: (box: Mailbox) => void) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: mailApi.create,
    onSuccess: (box) => {
      qc.setQueryData<Mailbox[]>(mailKeys.boxes, (list) => [box, ...(list ?? [])])
      onCreated(box)
    },
    onError: onMailError,
  })
}

export function useRefreshMailbox() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const patch = usePatchBox()
  return useMutation({
    mutationFn: ({ id }: { id: string; silent?: boolean }) => mailApi.refresh(id),
    onSuccess: ({ added, ...box }, { silent }) => {
      // the server poller may have stored mail already (added = 0) — compare totals instead
      const before = qc.getQueryData<Mailbox[]>(mailKeys.boxes)?.find((b) => b.id === box.id)?.total ?? box.total
      const fresh = Math.max(added, box.total - before)
      patch(box)
      void qc.invalidateQueries({ queryKey: mailKeys.messages(box.id) })
      if (!silent) toast(fresh ? t('mail.newMail', { count: fresh }) : t('mail.noNew'))
    },
    onError: (e, { silent }) => !silent && onMailError(e),
  })
}

export function useUpdateMailbox() {
  const patch = usePatchBox()
  return useMutation({ mutationFn: ({ id, ...body }: { id: string; note?: string; domain?: string }) => mailApi.update(id, body), onSuccess: patch, onError: onMailError })
}

export function useToggleStar(boxId: string | null) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (m: MailMessage) => mailApi.updateMessage(boxId!, m.id, { starred: !m.starred }),
    onMutate: (m) => {
      // optimistic: the star flips instantly
      qc.setQueryData<MailMessage[]>(mailKeys.messages(boxId!), (list) => list?.map((x) => (x.id === m.id ? { ...x, starred: !m.starred } : x)))
    },
    onSettled: () => qc.invalidateQueries({ queryKey: mailKeys.messages(boxId!) }),
  })
}

/** Ticks every `seconds` while enabled — drives the auto-refresh toggle. */
export function useInterval(enabled: boolean, seconds: number, fn: () => void) {
  const fnRef = useRef(fn)
  useEffect(() => {
    fnRef.current = fn
  })
  useEffect(() => {
    if (!enabled) return
    const id = setInterval(() => fnRef.current(), seconds * 1000)
    return () => clearInterval(id)
  }, [enabled, seconds])
}

/** Mounted by the shell: new mail pushed by the server poller (only the owner receives it). */
export function useMailRealtime() {
  const qc = useQueryClient()
  useRealtimeEvent<{ mailbox_id: string }>('mail.message', ({ data }) => {
    void qc.invalidateQueries({ queryKey: mailKeys.messages(data.mailbox_id) })
    void qc.invalidateQueries({ queryKey: mailKeys.boxes })
  })
}
