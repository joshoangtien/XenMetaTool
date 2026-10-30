import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { PasswordInput } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import type { AdminUser, RoleRow } from '../api'

export type UserForm = { email: string; name: string; password: string; roles: string[] }

type Props = {
  open: boolean
  user: AdminUser | null // null → create
  roles: RoleRow[]
  pending: boolean
  onClose: () => void
  onSubmit: (form: UserForm) => void
}

export function UserDialog({ open, user, roles, pending, onClose, onSubmit }: Props) {
  const { t } = useTranslation()
  const [form, setForm] = useState<UserForm>(() => ({ email: user?.email ?? '', name: user?.name ?? '', password: '', roles: user?.roles ?? ['user'] }))
  const toggle = (r: string) => setForm((f) => ({ ...f, roles: f.roles.includes(r) ? f.roles.filter((x) => x !== r) : [...f.roles, r] }))
  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit(form)
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{user ? t('users.form.editTitle') : t('users.form.createTitle')}</DialogTitle>
            {user && <DialogDescription>{user.email}</DialogDescription>}
          </DialogHeader>
          {!user && (
            <div className="grid gap-2">
              <Label htmlFor="u-email">{t('users.form.email')}</Label>
              <Input id="u-email" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="rounded-xl" />
            </div>
          )}
          <div className="grid gap-2">
            <Label htmlFor="u-name">{t('users.form.name')}</Label>
            <Input id="u-name" maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="rounded-xl" />
          </div>
          {!user && (
            <div className="grid gap-2">
              <Label htmlFor="u-password">{t('users.form.password')}</Label>
              <PasswordInput
                id="u-password"
                autoComplete="new-password"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                className="rounded-xl"
                showLabel={t('auth.show')}
                hideLabel={t('auth.hide')}
              />
              <p className="text-xs text-muted-foreground">{t('auth.passwordHint')}</p>
            </div>
          )}
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">{t('users.form.roles')}</legend>
            {roles.map((r) => (
              <label key={r.id} className="flex items-start gap-2.5 rounded-lg border p-2.5 text-sm has-[[data-state=checked]]:border-primary/40 has-[[data-state=checked]]:bg-primary/5">
                <Checkbox checked={form.roles.includes(r.name)} onCheckedChange={() => toggle(r.name)} className="mt-0.5" />
                <span>
                  <span className="font-mono text-xs font-medium">{r.name}</span>
                  {r.description && <span className="block text-xs text-muted-foreground">{r.description}</span>}
                </span>
              </label>
            ))}
          </fieldset>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t('users.form.cancel')}
            </Button>
            <Button type="submit" disabled={pending || (!user && (!form.email || form.password.length < 10))}>
              {user ? t('users.form.save') : t('users.form.create')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function PasswordDialog({ user, pending, onClose, onSubmit }: { user: AdminUser | null; pending: boolean; onClose: () => void; onSubmit: (pw: string) => void }) {
  const { t } = useTranslation()
  const [pw, setPw] = useState('')
  return (
    <Dialog open={!!user} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault()
            onSubmit(pw)
          }}
        >
          <DialogHeader>
            <DialogTitle>{t('users.form.passwordTitle', { email: user?.email ?? '' })}</DialogTitle>
            <DialogDescription>{t('users.form.passwordDesc')}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-2">
            <Label htmlFor="admin-pw">{t('users.form.newPassword')}</Label>
            <PasswordInput id="admin-pw" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} className="rounded-xl" showLabel={t('auth.show')} hideLabel={t('auth.hide')} />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t('users.form.cancel')}
            </Button>
            <Button type="submit" disabled={pending || pw.length < 10}>
              {t('users.form.save')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
