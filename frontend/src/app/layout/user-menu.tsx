import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { LogOut, UserRound } from 'lucide-react'
import { session, useMe } from '@/core/auth'
import { PlanBadge } from '@/shared/components'
import { Avatar, AvatarFallback } from '@/shared/components/ui/avatar'
import { Button } from '@/shared/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/shared/components/ui/dropdown-menu'

const initials = (s: string) =>
  s
    .split(/[\s@._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join('')

export function UserMenu() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const me = useMe()
  if (!me) return null
  const planLabel = i18n.exists(`plans.${me.plan.id}`) ? t(`plans.${me.plan.id}` as 'plans.pro') : me.plan.id

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className="ml-1 rounded-full" aria-label={t('user.profile')}>
          <Avatar className="size-8 ring-2 ring-border">
            <AvatarFallback className="bg-linear-to-br from-primary/20 to-fuchsia-500/20 text-xs font-semibold">{initials(me.name || me.email)}</AvatarFallback>
          </Avatar>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="font-normal">
          <div className="truncate text-sm font-medium">{me.name || me.email}</div>
          {me.name && <div className="truncate text-xs text-muted-foreground">{me.email}</div>}
          <div className="mt-2">
            <PlanBadge plan={me.plan.id} label={t('user.plan', { plan: planLabel })} />
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate('/profile')}>
          <UserRound /> {t('user.profile')}
        </DropdownMenuItem>
        <DropdownMenuItem
          variant="destructive"
          onSelect={() => {
            void session.logout().then(() => navigate('/login'))
          }}
        >
          <LogOut /> {t('user.logout')}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
