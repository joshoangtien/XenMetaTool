import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { parseTags } from '../lib'
import type { AccountCategory } from '../types'

const NONE = 'none'
const KEEP = 'keep'

type Props = {
  title: string
  /** undefined: tags only (bulk), where a shared note makes no sense */
  note?: string
  tags: string[]
  /** The account's platform's categories; empty hides the field. */
  categories: AccountCategory[]
  /** undefined: bulk, where leaving the field alone keeps each account's category */
  categoryId?: string | null
  pending: boolean
  onClose: () => void
  onSubmit: (values: { tags: string[]; note?: string; category_id?: string | null }) => void
}

export function EditDialog({ title, note, tags, categories, categoryId, pending, onClose, onSubmit }: Props) {
  const { t } = useTranslation()
  const [tagText, setTagText] = useState(tags.join('; '))
  const [noteText, setNoteText] = useState(note ?? '')
  const [category, setCategory] = useState(categoryId === undefined ? KEEP : (categoryId ?? NONE))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit({
      tags: parseTags(tagText),
      ...(note === undefined ? {} : { note: noteText }),
      ...(category === KEEP ? {} : { category_id: category === NONE ? null : category }),
    })
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>{t('accounts.track.tagsHint')}</DialogDescription>
          </DialogHeader>
          {categories.length > 0 && (
            <div className="grid gap-2">
              <Label htmlFor="ed-category">{t('accounts.track.category')}</Label>
              <Select value={category} onValueChange={setCategory}>
                <SelectTrigger id="ed-category" className="w-full rounded-xl">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {categoryId === undefined && <SelectItem value={KEEP}>{t('accounts.track.keepCategory')}</SelectItem>}
                  <SelectItem value={NONE}>{t('accounts.track.noCategory')}</SelectItem>
                  {categories.map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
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
