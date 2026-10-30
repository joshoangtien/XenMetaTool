import { useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { BadgeCheck, Check, CircleHelp, CircleX, Copy, CreditCard, Crown, KeyRound, Loader2, Lock, ShieldCheck } from 'lucide-react'
import { dateTime } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'
import { hash } from '../lib'
import type { Account, Platform } from '../types'

const GRADIENTS = [
  'from-violet-500 to-fuchsia-500',
  'from-sky-500 to-indigo-500',
  'from-emerald-500 to-teal-500',
  'from-amber-500 to-orange-500',
  'from-rose-500 to-pink-500',
  'from-cyan-500 to-blue-500',
]

export function AccountCell({ account, platform: p, showPlatform }: { account: Account; platform: Platform; showPlatform: boolean }) {
  const initials = account.email.slice(0, 2).toUpperCase()
  return (
    <div className="flex min-w-0 items-center gap-3">
      <div className="relative shrink-0">
        <div
          className={cn(
            'grid size-9 place-items-center rounded-full bg-linear-to-br text-xs font-semibold text-white shadow-sm',
            GRADIENTS[hash(account.email) % GRADIENTS.length],
          )}
        >
          {initials}
        </div>
        <span className="absolute -right-0.5 -bottom-0.5 size-3 rounded-full ring-2 ring-card" style={{ backgroundColor: p.color }} title={p.label} />
      </div>
      <div className="min-w-0">
        <div className="truncate font-medium" title={account.email}>
          {account.email}
        </div>
        {showPlatform && <div className="text-xs text-muted-foreground">{p.label}</div>}
      </div>
    </div>
  )
}

/** `onCopy` undefined → the user may not reveal passwords; only the mask is shown. */
export function PasswordCell({ account, onCopy }: { account: Account; onCopy?: (id: string) => Promise<boolean> }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  const tokens = account.credentials.filter((k) => k !== 'password')
  const tokenBadge = tokens.length > 0 && (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="inline-flex cursor-default items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 text-[10px] font-medium whitespace-nowrap text-muted-foreground">
          <KeyRound className="size-3" /> {t('accounts.tokens', { n: tokens.length })}
        </span>
      </TooltipTrigger>
      <TooltipContent>{tokens.map((k) => t(`accounts.cred.${k}`)).join(', ')}</TooltipContent>
    </Tooltip>
  )

  if (!account.has_password) {
    return (
      tokenBadge || (
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
          <ShieldCheck className="size-3.5 text-info" />
          {t('accounts.oauth')}
        </span>
      )
    )
  }

  const copy = async () => {
    if (onCopy && (await onCopy(account.id))) {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    }
  }

  return (
    <div className="flex items-center gap-1">
      <span className="font-mono text-sm tracking-wider text-muted-foreground">••••••••</span>
      {onCopy && (
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-xs" onClick={copy} aria-label={t('accounts.copy')}>
              <AnimatePresence mode="wait" initial={false}>
                <motion.span
                  key={String(copied)}
                  initial={{ scale: 0.5, opacity: 0 }}
                  animate={{ scale: 1, opacity: 1 }}
                  exit={{ scale: 0.5, opacity: 0 }}
                  transition={{ duration: 0.12 }}
                >
                  {copied ? <Check className="size-3 text-success" /> : <Copy className="size-3" />}
                </motion.span>
              </AnimatePresence>
            </Button>
          </TooltipTrigger>
          <TooltipContent>{t('accounts.copy')}</TooltipContent>
        </Tooltip>
      )}
      {tokenBadge}
    </div>
  )
}

export function ValidityBadge({ account }: { account: Account }) {
  const { t, i18n } = useTranslation()
  const { validity, checked_at, expires_at, check_error } = account
  const { cls, Icon } = {
    unknown: { cls: 'border-border bg-muted text-muted-foreground', Icon: CircleHelp },
    valid: { cls: 'border-success/25 bg-success/10 text-success', Icon: ShieldCheck },
    invalid: { cls: 'border-destructive/25 bg-destructive/10 text-destructive', Icon: CircleX },
  }[validity]
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Badge variant="outline" className={cn('cursor-default gap-1', cls)}>
          <Icon /> {t(`accounts.validity.${validity}`)}
          {check_error && <span aria-hidden className="size-1.5 rounded-full bg-warning" />}
        </Badge>
      </TooltipTrigger>
      <TooltipContent className="max-w-xs">
        <div>{checked_at ? t('accounts.checkedAt', { time: dateTime(checked_at, i18n.language) }) : t('accounts.neverChecked')}</div>
        {expires_at && <div>{t('accounts.expiresAt', { time: dateTime(expires_at, i18n.language) })}</div>}
        {check_error && <div>{check_error}</div>}
      </TooltipContent>
    </Tooltip>
  )
}

export function PlanBadge({ plan }: { plan: Account['plan'] }) {
  const { t } = useTranslation()
  if (plan === 'premium')
    return (
      <Badge className="gap-1 border-0 bg-linear-to-r from-amber-400 to-orange-500 font-mono text-[10px] tracking-wide text-white shadow-sm shadow-amber-500/30">
        <Crown /> {t('accounts.premium')}
      </Badge>
    )
  return plan === 'api_key' ? (
    <Badge variant="outline" className="gap-1 border-primary/25 bg-primary/10 font-mono text-[10px] tracking-wide text-primary">
      <KeyRound /> {t('accounts.apiKey')}
    </Badge>
  ) : (
    <Badge variant="outline" className="font-mono text-[10px] tracking-wide text-muted-foreground">
      {t('accounts.free')}
    </Badge>
  )
}

export function StateBadge({ state }: { state: Account['state'] }) {
  const { t } = useTranslation()
  return state === 'in_use' ? (
    <Badge variant="outline" className="gap-1.5 border-success/25 bg-success/10 text-success">
      <span className="size-1.5 rounded-full bg-current" /> {t('accounts.inUse')}
    </Badge>
  ) : (
    <Badge variant="outline" className="gap-1 border-border bg-muted text-muted-foreground">
      <Lock /> {t('accounts.locked')}
    </Badge>
  )
}

export function LifecycleBadge({ lifecycle }: { lifecycle: Account['lifecycle'] }) {
  const { t } = useTranslation()
  const map = {
    active: { cls: 'border-success/25 bg-success/10 text-success', icon: <span className="size-1.5 animate-pulse rounded-full bg-current" /> },
    creating: { cls: 'border-info/25 bg-info/10 text-info', icon: <Loader2 className="animate-spin" /> },
    paying: { cls: 'border-warning/25 bg-warning/10 text-warning', icon: <CreditCard /> },
    paid: { cls: 'border-primary/25 bg-primary/10 text-primary', icon: <BadgeCheck /> },
  }[lifecycle]
  return (
    <Badge variant="outline" className={cn('gap-1.5', map.cls)}>
      {map.icon} {t(`accounts.${lifecycle}`)}
    </Badge>
  )
}

export function UsageBar({ value }: { value: number }) {
  const tone = value >= 85 ? 'bg-destructive' : value >= 60 ? 'bg-warning' : 'bg-success'
  return (
    <div className="flex w-28 items-center gap-2">
      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
        <motion.div
          className={cn('h-full rounded-full', tone)}
          initial={{ width: 0 }}
          animate={{ width: `${value}%` }}
          transition={{ type: 'spring', stiffness: 120, damping: 20 }}
        />
      </div>
      <span className="w-8 text-right text-xs text-muted-foreground tabular-nums">{value}%</span>
    </div>
  )
}

export function ActionButton({ label, onClick, children, danger }: { label: string; onClick: () => void; children: ReactNode; danger?: boolean }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={label}
          onClick={onClick}
          className={cn('text-muted-foreground', danger ? 'hover:bg-destructive/10 hover:text-destructive' : 'hover:text-foreground')}
        >
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}
