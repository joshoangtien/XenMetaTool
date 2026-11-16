import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { menusForPermission } from '@/core/menus'
import { groupPermissions, type PermissionRow, type RoleRow } from '../api'

export type RoleForm = { name: string; description: string; permissions: string[] }

type Props = { role: RoleRow | null; permissions: PermissionRow[]; pending: boolean; onClose: () => void; onSubmit: (f: RoleForm) => void }

/** Create/edit a role with a permission checklist grouped by module. Wildcards (`accounts.*`) are expanded for editing. */
export function RoleDialog({ role, permissions, pending, onClose, onSubmit }: Props) {
  const { t, i18n } = useTranslation()
  const expand = (grants: string[]) =>
    new Set(permissions.map((p) => p.code).filter((c) => grants.some((g) => g === c || g === '*' || (g.endsWith('.*') && c.startsWith(g.slice(0, -1))))))
  const [form, setForm] = useState(() => ({ name: role?.name ?? '', description: role?.description ?? '', selected: expand(role?.permissions ?? []) }))

  const toggle = (codes: string[], on: boolean) =>
    setForm((f) => {
      const selected = new Set(f.selected)
      codes.forEach((c) => (on ? selected.add(c) : selected.delete(c)))
      return { ...f, selected }
    })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit({ name: form.name, description: form.description, permissions: [...form.selected] })
  }
  const moduleLabel = (m: string) => (i18n.exists(`users.roles.module.${m}`) ? t(`users.roles.module.${m}` as 'users.roles.module.accounts') : m)

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto rounded-2xl sm:max-w-lg">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{role ? t('users.roles.editTitle', { name: role.name }) : t('users.roles.createTitle')}</DialogTitle>
          </DialogHeader>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-2">
              <Label htmlFor="r-name">{t('users.roles.name')}</Label>
              <Input
                id="r-name"
                required
                pattern="[A-Za-z0-9_\-]+"
                title={t('users.roles.namePattern')}
                maxLength={64}
                disabled={role?.is_system}
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="rounded-xl font-mono"
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="r-desc">{t('users.roles.description')}</Label>
              <Input id="r-desc" maxLength={255} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="rounded-xl" />
            </div>
          </div>
          <div className="grid gap-3">
            <Label>{t('users.roles.permissions')}</Label>
            <p className="-mt-1 text-xs text-muted-foreground">{t('users.roles.menusHint')}</p>
            {groupPermissions(permissions).map(([mod, perms]) => {
              const codes = perms.map((p) => p.code)
              const all = codes.every((c) => form.selected.has(c))
              const some = codes.some((c) => form.selected.has(c))
              return (
                <fieldset key={mod} className="rounded-xl border p-3">
                  <legend className="px-1">
                    <span className="flex items-center gap-2 text-sm font-medium">
                      <Checkbox
                        checked={all ? true : some ? 'indeterminate' : false}
                        onCheckedChange={() => toggle(codes, !all)}
                        aria-label={moduleLabel(mod)}
                      />
                      {moduleLabel(mod)}
                    </span>
                  </legend>
                  <div className="mt-1 grid gap-1.5 sm:grid-cols-2">
                    {perms.map((p) => (
                      <label key={p.code} className="flex items-start gap-2 text-xs">
                        <Checkbox checked={form.selected.has(p.code)} onCheckedChange={(v) => toggle([p.code], v === true)} className="mt-0.5" />
                        <span>
                          <span className="font-mono">{p.code}</span>
                          <span className="block text-muted-foreground">{p.description}</span>
                          {menusForPermission(p.code).length > 0 && (
                            <span className="mt-0.5 block font-medium text-primary">
                              {t('users.roles.opensMenu', { menus: menusForPermission(p.code).map((m) => t(`${m.id}.title` as 'users.title')).join(', ') })}
                            </span>
                          )}
                        </span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              )
            })}
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t('users.form.cancel')}
            </Button>
            <Button type="submit" disabled={pending || form.name.length < 2}>
              {t('users.form.save')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
