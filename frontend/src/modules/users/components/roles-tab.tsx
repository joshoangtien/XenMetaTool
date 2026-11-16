import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Lock, Pencil, Plus, ShieldCheck, Trash2 } from 'lucide-react'
import { useCan } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { userKeys, usersApi, type RoleRow } from '../api'
import { RoleDialog, type RoleForm } from './role-dialog'
import { menusForGrants } from '@/core/menus'

export function RolesTab() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const can = useCan()
  const roles = useQuery({ queryKey: userKeys.roles, queryFn: usersApi.roles })
  const permissions = useQuery({ queryKey: userKeys.permissions, queryFn: usersApi.permissions, staleTime: Infinity })
  const [editing, setEditing] = useState<{ role: RoleRow | null } | null>(null)
  const onError = (e: unknown) => toast.error(describeError(e))
  const refresh = () => qc.invalidateQueries({ queryKey: userKeys.roles })

  const save = useMutation({
    mutationFn: ({ role, form }: { role: RoleRow | null; form: RoleForm }) => usersApi.saveRole(role?.id ?? null, form),
    onSuccess: () => {
      toast.success(t('users.saved'))
      setEditing(null)
      void refresh()
    },
    onError,
  })
  const remove = useMutation({
    mutationFn: (r: RoleRow) => usersApi.deleteRole(r.id),
    onSuccess: () => {
      toast.success(t('users.roles.deleted'))
      void refresh()
    },
    onError,
  })
  const writable = can('roles.write')

  return (
    <div className="p-4">
      {writable && (
        <div className="mb-4 flex justify-end">
          <Button size="sm" onClick={() => setEditing({ role: null })} disabled={!permissions.data}>
            <Plus /> {t('users.roles.add')}
          </Button>
        </div>
      )}
      {roles.isPending ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-32 rounded-xl" />
          ))}
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {roles.data?.map((r) => {
            const locked = r.name === 'admin'
            return (
              <div key={r.id} className="flex flex-col gap-3 rounded-xl border bg-card p-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="size-4 text-primary" />
                      <span className="font-mono text-sm font-semibold">{r.name}</span>
                      {r.is_system && (
                        <Badge variant="secondary" className="text-[10px]">
                          {t('users.roles.system')}
                        </Badge>
                      )}
                    </div>
                    {r.description && <p className="mt-1 text-xs text-muted-foreground">{r.description}</p>}
                  </div>
                  <span className="shrink-0 text-xs text-muted-foreground">{t('users.roles.users', { count: r.users })}</span>
                </div>
                <div className="flex flex-wrap gap-1">
                  {r.permissions.includes('*') ? (
                    <Badge className="bg-primary/10 text-primary" variant="outline">
                      {t('users.roles.all')}
                    </Badge>
                  ) : (
                    r.permissions.map((p) => (
                      <Badge key={p} variant="outline" className="font-mono text-[10px]">
                        {p}
                      </Badge>
                    ))
                  )}
                </div>
                <div className="border-t pt-2">
                  <div className="mb-1 label-mono text-muted-foreground">{t('users.roles.menus')}</div>
                  <div className="flex flex-wrap gap-1">
                    {menusForGrants(r.permissions).map((m) => (
                      <Badge key={m.id} variant="secondary" className="font-sans text-[11px]">
                        {t(`${m.id}.title` as 'users.title')}
                      </Badge>
                    ))}
                  </div>
                </div>
                {writable && (
                  <div className="mt-auto flex justify-end gap-1">
                    {locked ? (
                      <span className="flex items-center gap-1 text-xs text-muted-foreground" title={t('users.roles.adminLocked')}>
                        <Lock className="size-3" /> {t('users.roles.adminLocked')}
                      </span>
                    ) : (
                      <>
                        <Button size="sm" variant="ghost" onClick={() => setEditing({ role: r })} disabled={!permissions.data}>
                          <Pencil /> {t('users.edit')}
                        </Button>
                        {!r.is_system && (
                          <Button
                            size="sm"
                            variant="ghost"
                            className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                            onClick={() => window.confirm(t('users.roles.deleteConfirm', { name: r.name })) && remove.mutate(r)}
                          >
                            <Trash2 /> {t('users.roles.delete')}
                          </Button>
                        )}
                      </>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
      {editing && permissions.data && (
        <RoleDialog
          key={editing.role?.id ?? 'new'}
          role={editing.role}
          permissions={permissions.data}
          pending={save.isPending}
          onClose={() => setEditing(null)}
          onSubmit={(form) => save.mutate({ role: editing.role, form })}
        />
      )}
    </div>
  )
}
