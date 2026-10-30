import { useDeferredValue, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { KeyRound, LogOut, MoreHorizontal, Pencil, Plus, Power, Search, UsersRound } from 'lucide-react'
import { useCan, useMe } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { relativeTime } from '@/shared/lib/format'
import { useNow } from '@/shared/hooks/use-now'
import { cn } from '@/shared/lib/utils'
import { EmptyState, PlanBadge } from '@/shared/components'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/shared/components/ui/dropdown-menu'
import { Input } from '@/shared/components/ui/input'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { userKeys, usersApi, type AdminUser } from '../api'
import { PasswordDialog, UserDialog, type UserForm } from './user-dialog'

export function UsersTab() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const can = useCan()
  const me = useMe()
  const now = useNow()
  const [q, setQ] = useState('')
  const query = useDeferredValue(q.trim())
  const [dialog, setDialog] = useState<{ user: AdminUser | null } | null>(null)
  const [pwUser, setPwUser] = useState<AdminUser | null>(null)

  const users = useQuery({ queryKey: userKeys.users(query), queryFn: () => usersApi.list(query) })
  const roles = useQuery({ queryKey: userKeys.roles, queryFn: usersApi.roles, enabled: can('roles.read') || can('users.write') })
  const done = (msg: string) => () => {
    toast.success(msg)
    void qc.invalidateQueries({ queryKey: ['users'] })
  }
  const onError = (e: unknown) => toast.error(describeError(e))

  const save = useMutation({
    mutationFn: ({ user, form }: { user: AdminUser | null; form: UserForm }) =>
      user ? usersApi.update(user.id, { name: form.name, roles: form.roles }) : usersApi.create(form),
    onSuccess: (_, v) => {
      done(v.user ? t('users.saved') : t('users.created'))()
      setDialog(null)
    },
    onError,
  })
  const toggleActive = useMutation({ mutationFn: (u: AdminUser) => usersApi.update(u.id, { is_active: !u.is_active }), onSuccess: done(t('users.saved')), onError })
  const signOut = useMutation({
    mutationFn: (u: AdminUser) => usersApi.revokeSessions(u.id),
    onSuccess: (r) => toast.success(t('users.signedOut', { count: r.revoked })),
    onError,
  })
  const setPassword = useMutation({
    mutationFn: ({ user, pw }: { user: AdminUser; pw: string }) => usersApi.setPassword(user.id, pw),
    onSuccess: () => {
      toast.success(t('users.saved'))
      setPwUser(null)
    },
    onError,
  })

  const writable = can('users.write')
  const rows = users.data?.items ?? []

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('users.search')} className="h-9 rounded-xl pl-9" aria-label={t('users.search')} />
        </div>
        {writable && (
          <Button size="sm" onClick={() => setDialog({ user: null })}>
            <Plus /> {t('users.add')}
          </Button>
        )}
      </div>

      {users.isPending ? (
        <div className="space-y-2 p-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full rounded-lg" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <EmptyState icon={UsersRound} title={t('users.empty')} />
      ) : (
        <Table>
          <TableHeader className="bg-muted/40">
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4">{t('users.colUser')}</TableHead>
              <TableHead>{t('users.colRoles')}</TableHead>
              <TableHead>{t('users.colPlan')}</TableHead>
              <TableHead>{t('users.colStatus')}</TableHead>
              <TableHead>{t('users.colLastLogin')}</TableHead>
              <TableHead className="w-12 pr-4" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((u) => (
              <TableRow key={u.id} className={cn(!u.is_active && 'opacity-60')}>
                <TableCell className="max-w-64 pl-4">
                  <div className="flex items-center gap-2 truncate font-medium">
                    {u.name || u.email}
                    {u.id === me?.id && (
                      <Badge variant="secondary" className="text-[10px]">
                        {t('users.you')}
                      </Badge>
                    )}
                  </div>
                  {u.name && <div className="truncate text-xs text-muted-foreground">{u.email}</div>}
                </TableCell>
                <TableCell>
                  <div className="flex flex-wrap gap-1">
                    {u.roles.map((r) => (
                      <Badge key={r} variant="outline" className={cn('font-mono text-[10px]', r === 'admin' && 'border-primary/30 bg-primary/10 text-primary')}>
                        {r}
                      </Badge>
                    ))}
                  </div>
                </TableCell>
                <TableCell>
                  <PlanBadge plan={u.plan} label={i18n.exists(`plans.${u.plan}`) ? t(`plans.${u.plan}` as 'plans.pro') : u.plan} />
                </TableCell>
                <TableCell>
                  <Badge variant="outline" className={u.is_active ? 'border-success/25 bg-success/10 text-success' : 'text-muted-foreground'}>
                    {u.is_active ? t('users.active') : t('users.disabled')}
                  </Badge>
                </TableCell>
                <TableCell className="text-xs whitespace-nowrap text-muted-foreground">
                  {u.last_login_at ? (relativeTime(u.last_login_at, i18n.language, now) ?? t('accounts.justNow')) : t('users.never')}
                </TableCell>
                <TableCell className="pr-4 text-right">
                  {writable && (
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" size="icon-sm" aria-label={t('users.edit')}>
                          <MoreHorizontal />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onSelect={() => setDialog({ user: u })}>
                          <Pencil /> {t('users.edit')}
                        </DropdownMenuItem>
                        <DropdownMenuItem onSelect={() => setPwUser(u)}>
                          <KeyRound /> {t('users.setPassword')}
                        </DropdownMenuItem>
                        <DropdownMenuItem onSelect={() => signOut.mutate(u)}>
                          <LogOut /> {t('users.signOutAll')}
                        </DropdownMenuItem>
                        {u.id !== me?.id && (
                          <>
                            <DropdownMenuSeparator />
                            <DropdownMenuItem variant={u.is_active ? 'destructive' : 'default'} onSelect={() => toggleActive.mutate(u)}>
                              <Power /> {u.is_active ? t('users.disable') : t('users.enable')}
                            </DropdownMenuItem>
                          </>
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      {dialog && (
        <UserDialog
          open
          key={dialog.user?.id ?? 'new'}
          user={dialog.user}
          roles={roles.data ?? []}
          pending={save.isPending}
          onClose={() => setDialog(null)}
          onSubmit={(form) => save.mutate({ user: dialog.user, form })}
        />
      )}
      <PasswordDialog
        key={pwUser?.id ?? 'none'}
        user={pwUser}
        pending={setPassword.isPending}
        onClose={() => setPwUser(null)}
        onSubmit={(pw) => pwUser && setPassword.mutate({ user: pwUser, pw })}
      />
    </>
  )
}
