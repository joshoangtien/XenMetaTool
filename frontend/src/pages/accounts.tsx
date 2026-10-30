import { useMemo, useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import {
  AppWindowMac,
  BadgeCheck,
  Check,
  ChevronLeft,
  ChevronRight,
  Crown,
  Copy,
  CreditCard,
  KeyRound,
  Loader2,
  Lock,
  LogOut,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
  UsersRound,
  X,
} from 'lucide-react'
import type { Account } from '@/lib/api'
import { cn } from '@/lib/utils'
import { dateTime, relativeTime, useNow } from '@/lib/format'
import { openExternal, platformOf, platforms } from '@/lib/platforms'
import { useAccounts } from '@/hooks/use-accounts'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { EmptyState, item, PageHeader } from '@/components/app/shared'

const MotionCard = motion.create(Card)

/* ---------- cells ---------- */

const GRADIENTS = [
  'from-violet-500 to-fuchsia-500',
  'from-sky-500 to-indigo-500',
  'from-emerald-500 to-teal-500',
  'from-amber-500 to-orange-500',
  'from-rose-500 to-pink-500',
  'from-cyan-500 to-blue-500',
]

function hash(s: string) {
  let h = 0
  for (const c of s) h = (h * 31 + c.charCodeAt(0)) | 0
  return Math.abs(h)
}

function AccountCell({ account, showPlatform }: { account: Account; showPlatform: boolean }) {
  const p = platformOf(account.platform)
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
        <span className={cn('absolute -right-0.5 -bottom-0.5 size-3 rounded-full ring-2 ring-card', p.dot)} title={p.label} />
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

function PasswordCell({ account, onCopy }: { account: Account; onCopy: (id: string) => Promise<boolean> }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)

  if (!account.has_password) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
        <ShieldCheck className="size-3.5 text-info" />
        {t('accounts.oauth')}
      </span>
    )
  }

  const copy = async () => {
    if (await onCopy(account.id)) {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    }
  }

  return (
    <div className="flex items-center gap-1">
      <span className="font-mono text-sm tracking-wider text-muted-foreground">••••••••</span>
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
    </div>
  )
}

function PlanBadge({ plan }: { plan: Account['plan'] }) {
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

function StateBadge({ state }: { state: Account['state'] }) {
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

function LifecycleBadge({ lifecycle }: { lifecycle: Account['lifecycle'] }) {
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

function UsageBar({ value }: { value: number }) {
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

function ActionButton({ label, onClick, children, danger }: { label: string; onClick: () => void; children: ReactNode; danger?: boolean }) {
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

/** 0-based page indexes to show, with null for "…": 1 … 4 5 6 … 28 */
function pageNumbers(current: number, count: number): (number | null)[] {
  if (count <= 7) return Array.from({ length: count }, (_, i) => i)
  const pages = new Set([0, count - 1, current - 1, current, current + 1].filter((n) => n >= 0 && n < count))
  const sorted = [...pages].sort((a, b) => a - b)
  return sorted.flatMap((n, i) => (i > 0 && n - sorted[i - 1] > 1 ? [null, n] : [n]))
}

/* ---------- page ---------- */

export default function AccountsPage() {
  const { t, i18n } = useTranslation()
  const [tab, setTab] = useState('all')
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [syncing, setSyncing] = useState<Set<string>>(new Set())
  const [confirm, setConfirm] = useState<string[] | null>(null)
  const [page, setPage] = useState(0)
  const [pageSize, setPageSize] = useState(50)
  const now = useNow()
  const { accounts, loading, counts, refresh, sync, logout, remove, copyPassword } = useAccounts(tab)

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    return q ? accounts.filter((a) => a.email.toLowerCase().includes(q)) : accounts
  }, [accounts, query])

  // clamp when the list shrinks (delete, search) below the current page
  const pageCount = Math.max(1, Math.ceil(visible.length / pageSize))
  const current = Math.min(page, pageCount - 1)
  const pageRows = visible.slice(current * pageSize, (current + 1) * pageSize)

  const allChecked = pageRows.length > 0 && pageRows.every((a) => selected.has(a.id))
  const someChecked = pageRows.some((a) => selected.has(a.id))

  // header checkbox acts on the current page
  const toggleAll = () =>
    setSelected((s) => {
      const n = new Set(s)
      for (const a of pageRows) {
        if (allChecked) n.delete(a.id)
        else n.add(a.id)
      }
      return n
    })
  const toggle = (id: string) =>
    setSelected((s) => {
      const n = new Set(s)
      if (n.has(id)) n.delete(id)
      else n.add(id)
      return n
    })

  const changeTab = (v: string) => {
    setTab(v)
    setPage(0)
    setSelected(new Set())
  }

  const doSync = async (id: string) => {
    setSyncing((s) => new Set(s).add(id))
    await Promise.all([sync(id), new Promise((r) => setTimeout(r, 500))]) // keep the spin visible
    setSyncing((s) => {
      const n = new Set(s)
      n.delete(id)
      return n
    })
  }

  const doDelete = async () => {
    if (!confirm) return
    await remove(confirm)
    setSelected((s) => new Set([...s].filter((id) => !confirm.includes(id))))
    setConfirm(null)
  }

  const showPlatform = tab === 'all'

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader
        title={t('accounts.title')}
        description={t('accounts.subtitle')}
        actions={
          <Button variant="outline" onClick={refresh} className="rounded-xl">
            <RefreshCw /> {t('accounts.refresh')}
          </Button>
        }
      />

      <MotionCard variants={item} className="gap-0 overflow-hidden rounded-2xl py-0 shadow-soft">
        {/* platform tabs + search */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
          <Tabs value={tab} onValueChange={changeTab} className="max-w-full overflow-x-auto overflow-y-hidden">
            <TabsList className="h-9">
              {[{ key: 'all', label: t('accounts.all'), dot: '' }, ...platforms].map((p) => (
                <TabsTrigger key={p.key} value={p.key} className="gap-1.5 px-3 text-xs">
                  {p.dot && <span className={cn('size-1.5 rounded-full', p.dot)} />}
                  {p.label}
                  <span className="rounded bg-muted px-1 text-[10px] text-muted-foreground tabular-nums">{counts[p.key] ?? 0}</span>
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => {
                setQuery(e.target.value)
                setPage(0)
              }}
              placeholder={t('accounts.search')} className="h-9 rounded-xl pl-9" />
          </div>
        </div>

        {/* bulk action bar */}
        <AnimatePresence initial={false}>
          {selected.size > 0 && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ type: 'spring', stiffness: 420, damping: 36 }}
              className="overflow-hidden border-b bg-primary/5"
            >
              <div className="flex items-center gap-3 px-4 py-2 text-sm">
                <span className="font-medium">{t('accounts.selected', { count: selected.size })}</span>
                <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())} className="text-muted-foreground">
                  <X /> {t('accounts.clearSelection')}
                </Button>
                <Button size="sm" variant="destructive" className="ml-auto" onClick={() => setConfirm([...selected])}>
                  <Trash2 /> {t('accounts.deleteSelected')}
                </Button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* table */}
        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-12 w-full rounded-lg" />
            ))}
          </div>
        ) : visible.length === 0 ? (
          <EmptyState icon={UsersRound} title={query ? t('accounts.noMatch') : t('accounts.empty')} hint={query ? undefined : t('accounts.emptyHint')} />
        ) : (
          <Table>
            <TableHeader className="bg-muted/40">
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-10 pl-4">
                  <Checkbox checked={allChecked ? true : someChecked ? 'indeterminate' : false} onCheckedChange={toggleAll} aria-label="select all" />
                </TableHead>
                <TableHead>{t('accounts.colAccount')}</TableHead>
                <TableHead>{t('accounts.colPassword')}</TableHead>
                <TableHead>{t('accounts.colType')}</TableHead>
                <TableHead>{t('accounts.colState')}</TableHead>
                <TableHead>{t('accounts.colUsage')}</TableHead>
                <TableHead>{t('accounts.colLifecycle')}</TableHead>
                <TableHead>{t('accounts.colTime')}</TableHead>
                <TableHead className="cell-sticky-end pr-4 text-right">{t('accounts.colActions')}</TableHead>
              </TableRow>
            </TableHeader>
            {/* keyed by page: a page change swaps the body instead of animating 50 exits */}
            <TableBody key={`${tab}-${current}-${pageSize}`}>
              <AnimatePresence initial={false}>
                {pageRows.map((a) => {
                  const p = platformOf(a.platform)
                  const isSel = selected.has(a.id)
                  return (
                    <motion.tr
                      key={a.id}
                      layout="position"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0, x: -12 }}
                      transition={{ duration: 0.18 }}
                      data-state={isSel ? 'selected' : undefined}
                      className="border-b transition-colors hover:bg-muted/40 data-[state=selected]:bg-primary/5"
                    >
                      <TableCell className="pl-4">
                        <Checkbox checked={isSel} onCheckedChange={() => toggle(a.id)} aria-label={a.email} />
                      </TableCell>
                      <TableCell className="max-w-56">
                        <AccountCell account={a} showPlatform={showPlatform} />
                      </TableCell>
                      <TableCell>
                        <PasswordCell account={a} onCopy={copyPassword} />
                      </TableCell>
                      <TableCell>
                        <PlanBadge plan={a.plan} />
                      </TableCell>
                      <TableCell>
                        <StateBadge state={a.state} />
                      </TableCell>
                      <TableCell>
                        <UsageBar value={a.usage} />
                      </TableCell>
                      <TableCell>
                        <LifecycleBadge lifecycle={a.lifecycle} />
                      </TableCell>
                      <TableCell>
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <span className="cursor-default text-xs whitespace-nowrap text-muted-foreground tabular-nums">
                              {relativeTime(a.used_since, i18n.language, now) ?? t('accounts.justNow')}
                            </span>
                          </TooltipTrigger>
                          <TooltipContent>{dateTime(a.used_since, i18n.language)}</TooltipContent>
                        </Tooltip>
                      </TableCell>
                      <TableCell className="cell-sticky-end pr-4">
                        <div className="flex justify-end gap-0.5">
                          <ActionButton label={t('accounts.sync')} onClick={() => doSync(a.id)}>
                            <RefreshCw className={cn(syncing.has(a.id) && 'animate-spin')} />
                          </ActionButton>
                          <ActionButton label={t('accounts.logout')} onClick={() => logout(a.id)}>
                            <LogOut />
                          </ActionButton>
                          {a.lifecycle === 'paid' ? (
                            // empty slot keeps the icons lined up with the rows that still show it
                            <span aria-hidden className="size-8 shrink-0" />
                          ) : (
                            <ActionButton label={t('accounts.pay')} onClick={() => openExternal(p.billingUrl)}>
                              <CreditCard />
                            </ActionButton>
                          )}
                          <ActionButton label={t('accounts.openBrowser')} onClick={() => openExternal(p.url)}>
                            <AppWindowMac />
                          </ActionButton>
                          <ActionButton danger label={t('accounts.delete')} onClick={() => setConfirm([a.id])}>
                            <Trash2 />
                          </ActionButton>
                        </div>
                      </TableCell>
                    </motion.tr>
                  )
                })}
              </AnimatePresence>
            </TableBody>
          </Table>
        )}

        {/* pagination */}
        {!loading && visible.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t px-4 py-3 text-sm">
            <div className="flex items-center gap-2 text-muted-foreground">
              <span>{t('accounts.perPage')}</span>
              <Select
                value={String(pageSize)}
                onValueChange={(v) => {
                  setPageSize(Number(v))
                  setPage(0)
                }}
              >
                <SelectTrigger size="sm" className="w-20 rounded-lg">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {[25, 50, 100, 200].map((n) => (
                    <SelectItem key={n} value={String(n)}>
                      {n}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <span className="tabular-nums">
                {t('accounts.range', {
                  from: current * pageSize + 1,
                  to: current * pageSize + pageRows.length,
                  total: visible.length,
                })}
              </span>
            </div>
            <div className="flex items-center gap-1">
              <Button variant="outline" size="icon-sm" aria-label={t('accounts.prev')} disabled={current === 0} onClick={() => setPage(current - 1)}>
                <ChevronLeft />
              </Button>
              {pageNumbers(current, pageCount).map((n, i) =>
                n === null ? (
                  <span key={`gap${i}`} className="px-1 text-muted-foreground">
                    …
                  </span>
                ) : (
                  <Button
                    key={n}
                    size="icon-sm"
                    variant={n === current ? 'default' : 'ghost'}
                    className="tabular-nums"
                    onClick={() => setPage(n)}
                  >
                    {n + 1}
                  </Button>
                ),
              )}
              <Button
                variant="outline"
                size="icon-sm"
                aria-label={t('accounts.next')}
                disabled={current >= pageCount - 1}
                onClick={() => setPage(current + 1)}
              >
                <ChevronRight />
              </Button>
            </div>
          </div>
        )}
      </MotionCard>

      {/* delete confirmation */}
      <Dialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <DialogContent className="rounded-2xl sm:max-w-md">
          <DialogHeader>
            <div className="mb-2 grid size-10 place-items-center rounded-xl bg-destructive/10 text-destructive">
              <Trash2 className="size-5" />
            </div>
            <DialogTitle>{t('accounts.confirmTitle', { count: confirm?.length ?? 0 })}</DialogTitle>
            <DialogDescription>{t('accounts.confirmDesc')}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(null)}>
              {t('accounts.cancel')}
            </Button>
            <Button variant="destructive" onClick={doDelete}>
              <Trash2 /> {t('accounts.delete')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
