import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import type { AccountCategory, AccountType, CredentialKind, NewAccount, Platform } from '../types'

const NONE = 'none'

type Props = {
  platforms: Platform[]
  types: AccountType[]
  categories: AccountCategory[]
  initial?: string
  pending: boolean
  onClose: () => void
  onSubmit: (b: NewAccount) => void
}

/** The secret fields come from the platform: each plugin says which credentials it uses. */
export function AddDialog({ platforms, types, categories, initial, pending, onClose, onSubmit }: Props) {
  const { t } = useTranslation()
  const [key, setKey] = useState(platforms.some((p) => p.key === initial) ? initial! : (platforms[0]?.key ?? ''))
  const [email, setEmail] = useState('')
  const [plan, setPlan] = useState(types[0]?.key ?? 'free')
  const [category, setCategory] = useState(NONE)
  const [secrets, setSecrets] = useState<Partial<Record<CredentialKind, string>>>({})
  const kinds = platforms.find((p) => p.key === key)?.credentials ?? []
  const own = categories.filter((c) => c.platform === key)

  const submit = (e: FormEvent) => {
    e.preventDefault()
    // only what the selected platform uses: another platform's field may still hold a value
    const credentials = Object.fromEntries(kinds.flatMap((k) => (secrets[k] ? [[k, secrets[k]]] : [])))
    onSubmit({ platform: key, email: email.trim(), plan, category_id: category === NONE ? null : category, credentials })
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto rounded-2xl sm:max-w-md">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t('accounts.addTitle')}</DialogTitle>
            <DialogDescription>{t('accounts.addHint')}</DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-2">
              <Label htmlFor="a-platform">{t('accounts.platform')}</Label>
              <Select
                value={key}
                onValueChange={(v) => {
                  setKey(v)
                  setCategory(NONE) // categories belong to one platform
                }}
              >
                <SelectTrigger id="a-platform" className="w-full rounded-xl">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {platforms.map((p) => (
                    <SelectItem key={p.key} value={p.key}>
                      {p.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid gap-2">
              <Label htmlFor="a-plan">{t('accounts.colType')}</Label>
              <Select value={plan} onValueChange={setPlan}>
                <SelectTrigger id="a-plan" className="w-full rounded-xl">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {types.map((type) => (
                    <SelectItem key={type.key} value={type.key}>
                      {type.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          {own.length > 0 && (
            <div className="grid gap-2">
              <Label htmlFor="a-category">{t('accounts.track.category')}</Label>
              <Select value={category} onValueChange={setCategory}>
                <SelectTrigger id="a-category" className="w-full rounded-xl">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>{t('accounts.track.noCategory')}</SelectItem>
                  {own.map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
          <div className="grid gap-2">
            <Label htmlFor="a-email">{t('accounts.email')}</Label>
            <Input id="a-email" type="email" required maxLength={320} autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} className="rounded-xl" />
          </div>
          {kinds.map((k) => (
            <div key={k} className="grid gap-2">
              <Label htmlFor={`a-${k}`}>{t(`accounts.cred.${k}`)}</Label>
              <Input
                id={`a-${k}`}
                type="password"
                maxLength={16384}
                autoComplete="new-password"
                value={secrets[k] ?? ''}
                onChange={(e) => setSecrets({ ...secrets, [k]: e.target.value })}
                className="rounded-xl"
              />
            </div>
          ))}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t('accounts.cancel')}
            </Button>
            <Button type="submit" disabled={pending}>
              {t('accounts.add')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
