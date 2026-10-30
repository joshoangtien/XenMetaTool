import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { parseTags } from '../lib'

type Props = {
  title: string
  /** undefined: tags only (bulk), where a shared note makes no sense */
  note?: string
  tags: string[]
  pending: boolean
  onClose: () => void
  onSubmit: (values: { tags: string[]; note?: string }) => void
}

export function EditDialog({ title, note, tags, pending, onClose, onSubmit }: Props) {
  const { t } = useTranslation()
  const [tagText, setTagText] = useState(tags.join('; '))
  const [noteText, setNoteText] = useState(note ?? '')

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit({ tags: parseTags(tagText), ...(note === undefined ? {} : { note: noteText }) })
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>{t('accounts.track.tagsHint')}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-2">
            <Label htmlFor="ed-tags">{t('accounts.track.tags')}</Label>
            <Input id="ed-tags" autoComplete="off" value={tagText} onChange={(e) => setTagText(e.target.value)} className="rounded-xl" />
          </div>
          {note !== undefined && (
            <div className="grid gap-2">
              <Label htmlFor="ed-note">{t('accounts.track.note')}</Label>
              <textarea
                id="ed-note"
                rows={3}
                maxLength={2000}
                value={noteText}
                onChange={(e) => setNoteText(e.target.value)}
                className="w-full rounded-xl border bg-transparent px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
            </div>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t('accounts.cancel')}
            </Button>
            <Button type="submit" disabled={pending}>
              {t('accounts.track.save')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
