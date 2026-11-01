import { useMemo, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { AppWindowMac, CreditCard, Download, Globe, Loader2, LogOut, Pencil, Plus, RefreshCw, Search, Tag, Trash2, Upload, UsersRound, X } from 'lucide-react'
import { useCan } from '@/core/auth'
import { isTauri, openExternal } from '@/core/platform'
import { cn } from '@/shared/lib/utils'
import { dateTime, relativeTime } from '@/shared/lib/format'
import { useNow } from '@/shared/hooks/use-now'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from '@/shared/components/ui/dropdown-menu'
import { Input } from '@/shared/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'
import { EmptyState, item, PageHeader } from '@/shared/components'
import { AccountCell, ActionButton, LifecycleBadge, PasswordCell, PlanBadge, StateBadge, UsageBar, ValidityBadge, ValidityItems } from './components/cells'
import { AddDialog } from './components/add-dialog'
import { DeleteDialog } from './components/delete-dialog'
import { EditDialog } from './components/edit-dialog'
import { ExportDialog } from './components/export-dialog'
import { ImportDialog } from './components/import-dialog'
import { Pagination } from './components/pagination'
import { useAccountActions, useAccountCounts, useAccounts, useAccountTransfer, useCatalog, usePlatforms } from './hooks'
import { actionIcon, actionLabel, allTags, filterAccounts, platformOf, sharedActions, sortAccounts, summarize, typeOf } from './lib'
import { VALIDITIES, type Account, type SortMode, type Validity } from './types'

const MotionCard = motion.create(Card)

export default function AccountsPage() {
  const { t, i18n } = useTranslation()
  const [tab, setTab] = useState('all')
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [running, setRunning] = useState<Set<string>>(new Set()) // `${account}:${action}`
  const [confirm, setConfirm] = useState<string[] | null>(null)
  const [adding, setAdding] = useState(false)
  const [transfer, setTransfer] = useState<'import' | 'export' | null>(null)
  const [editing, setEditing] = useState<Account | 'bulk' | null>(null)
  const [validityFilter, setValidityFilter] = useState<Validity | 'all'>('all')
  const [tagFilter, setTagFilter] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [sort, setSort] = useState<SortMode>('recent')
  const [page, setPage] = useState(0)
  const [pageSize, setPageSize] = useState(50)
  const now = useNow()
  const can = useCan()
  const canWrite = can('accounts.write')
  const canDelete = can('accounts.delete')
  const canSelect = canWrite || canDelete
  const list = useAccounts(tab)
  const { data: counts = {} } = useAccountCounts()
  const { data: platforms = [] } = usePlatforms()
  const { data: catalog } = useCatalog()
  const types = catalog?.types ?? []
  const categories = useMemo(() => catalog?.categories ?? [], [catalog])
  const { create, runAction, bulkAction, patchAccount, bulkUpdate, logout, remove, copyPassword, copyTotp, openProfile } = useAccountActions()
  const { exportFile } = useAccountTransfer()
  const accounts = useMemo(() => list.data ?? [], [list.data])
  const loading = list.isPending

  const visible = useMemo(
    () => sortAccounts(filterAccounts(accounts, { query, validity: validityFilter, tag: tagFilter, category: categoryFilter }), sort),
    [accounts, query, validityFilter, tagFilter, categoryFilter, sort],
  )
  const summary = useMemo(() => summarize(accounts), [accounts])
  const tags = useMemo(() => allTags(accounts), [accounts])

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
    setTagFilter('')
    setCategoryFilter('')
  }

  const doAction = async (id: string, action: string) => {
    const key = `${id}:${action}`
    setRunning((s) => new Set(s).add(key))
    await runAction.mutateAsync({ id, action }).catch(() => {}) // reported by the mutation
    setRunning((s) => {
      const n = new Set(s)
      n.delete(key)
      return n
    })
  }

  const doDelete = async () => {
    if (!confirm) return
    await remove.mutateAsync(confirm).catch(() => {})
    setSelected((s) => new Set([...s].filter((id) => !confirm.includes(id))))
    setConfirm(null)
  }

  const doBulkAction = (action: string) =>
    bulkAction.mutate({ action, ids: [...selected], language: i18n.language }, { onSuccess: () => setSelected(new Set()) })

  const selectedActions = canWrite ? sharedActions(accounts.filter((a) => selected.has(a.id)), platforms) : []
  const showPlatform = tab === 'all'
  const canReveal = can('accounts.reveal_password')
  const pickValidity = (v: Validity | 'all') => {
    setValidityFilter(v)
    setPage(0)
  }
  const categoryName = (id: string | null) => categories.find((c) => c.id === id)?.name
  const tabCategories = categories.filter((c) => c.platform === tab)
  // a category belongs to one platform, so bulk filing needs a selection on just one
  const selectedPlatforms = new Set(accounts.filter((a) => selected.has(a.id)).map((a) => a.platform))
  const bulkCategories = selectedPlatforms.size === 1 ? categories.filter((c) => selectedPlatforms.has(c.platform)) : []
  const editCategories = editing === 'bulk' ? bulkCategories : editing ? categories.filter((c) => c.platform === editing.platform) : []
  const saveEdit = ({ tags: nextTags, ...rest }: { tags: string[]; note?: string; category_id?: string | null }) => {
    if (editing === 'bulk') bulkUpdate.mutate({ ids: [...selected], add_tags: nextTags, ...rest }, { onSuccess: () => setEditing(null) })
    else if (editing) patchAccount.mutate({ id: editing.id, tags: nextTags, ...rest }, { onSuccess: () => setEditing(null) })
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader
        title={t('accounts.title')}
        description={t('accounts.subtitle')}
        actions={
          <>
            <Button variant="outline" onClick={() => void list.refetch()} disabled={list.isFetching} className="rounded-xl">
              <RefreshCw className={cn(list.isFetching && 'animate-spin')} /> {t('accounts.refresh')}
            </Button>
            <Button variant="outline" onClick={() => setTransfer('export')} className="rounded-xl">
              <Download /> {t('accounts.transfer.export')}
            </Button>
            {canWrite && (
              <Button variant="outline" onClick={() => setTransfer('import')} className="rounded-xl">
                <Upload /> {t('accounts.transfer.import')}
              </Button>
            )}
            {canWrite && platforms.length > 0 && (
              <Button onClick={() => setAdding(true)} className="rounded-xl">
                <Plus /> {t('accounts.add')}
              </Button>
            )}
          </>
        }
      />

      {/* overview of the open tab: click a status to list only those */}
      <div className="mb-3 flex flex-wrap gap-2">
        {([['all', summary.total], ...VALIDITIES.map((v) => [v, summary[v]] as const)] as const).map(([key, count]) => (
          <button
            key={key}
            type="button"
            aria-pressed={validityFilter === key}
            onClick={() => pickValidity(key)}
            className={cn(
              'flex items-center gap-2 rounded-xl border bg-card px-3 py-1.5 text-xs shadow-soft outline-none transition-colors hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring',
              validityFilter === key && 'border-primary/40 bg-primary/8',
            )}
          >
            <span className="text-muted-foreground">{key === 'all' ? t('accounts.all') : t(`accounts.validity.${key}`)}</span>
            <span className="font-semibold tabular-nums">{count}</span>
          </button>
        ))}
        <span className="flex items-center px-2 text-xs text-muted-foreground">{t('accounts.track.unchecked', { count: summary.unchecked })}</span>
      </div>

      <MotionCard variants={item} className="gap-0 overflow-hidden rounded-2xl py-0 shadow-soft">
        {/* platform tabs + search */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
          <Tabs value={tab} onValueChange={changeTab} className="max-w-full overflow-x-auto overflow-y-hidden">
            <TabsList className="h-9">
              {[{ key: 'all', label: t('accounts.all'), color: '' }, ...platforms].map((p) => (
                <TabsTrigger key={p.key} value={p.key} className="gap-1.5 px-3 text-xs">
                  {p.color && <span className="size-1.5 rounded-full" style={{ backgroundColor: p.color }} />}
                  {p.label}
                  <span className="rounded bg-muted px-1 text-[10px] text-muted-foreground tabular-nums">{counts[p.key] ?? 0}</span>
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          {tabCategories.length > 0 && (
            <Select
              value={categoryFilter || 'all'}
              onValueChange={(v) => {
                setCategoryFilter(v === 'all' ? '' : v)
                setPage(0)
              }}
            >
              <SelectTrigger aria-label={t('accounts.track.category')} className="h-9 w-36 rounded-xl text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t('accounts.track.allCategories')}</SelectItem>
                {tabCategories.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          {tags.length > 0 && (
            <Select
              value={tagFilter || 'all'}
              onValueChange={(v) => {
                setTagFilter(v === 'all' ? '' : v)
                setPage(0)
              }}
            >
              <SelectTrigger aria-label={t('accounts.track.tags')} className="h-9 w-36 rounded-xl text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t('accounts.track.allTags')}</SelectItem>
                {tags.map((tag) => (
                  <SelectItem key={tag} value={tag}>
                    {tag}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          <Select
            value={sort}
            onValueChange={(v) => {
              setSort(v as SortMode)
              setPage(0)
            }}
          >
            <SelectTrigger aria-label={t('accounts.track.sort')} className="h-9 w-44 rounded-xl text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="recent">{t('accounts.track.sortRecent')}</SelectItem>
              <SelectItem value="stalest">{t('accounts.track.sortStalest')}</SelectItem>
            </SelectContent>
          </Select>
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
        </div>

        {/* bulk action bar */}
        <AnimatePresence initial={false}>
          {canSelect && selected.size > 0 && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ type: 'spring', stiffness: 420, damping: 36 }}
              className="overflow-hidden border-b bg-primary/5"
            >
              <div className="flex flex-wrap items-center gap-3 px-4 py-2 text-sm">
                <span className="font-medium">{t('accounts.selected', { count: selected.size })}</span>
                <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())} className="text-muted-foreground">
                  <X /> {t('accounts.clearSelection')}
                </Button>
                <div className="ml-auto flex flex-wrap gap-2">
                  {canWrite && (
                    <>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button size="sm" variant="outline" disabled={bulkUpdate.isPending}>
                            {t('accounts.track.markAs')}
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <ValidityItems onMark={(validity) => bulkUpdate.mutate({ ids: [...selected], validity })} />
                        </DropdownMenuContent>
                      </DropdownMenu>
                      <Button size="sm" variant="outline" onClick={() => setEditing('bulk')}>
                        <Tag /> {t('accounts.track.addTags')}
                      </Button>
                    </>
                  )}
                  {selectedActions.map((action) => {
                    const Icon = actionIcon(action.id)
                    return (
                      <Button key={action.id} size="sm" variant="outline" disabled={bulkAction.isPending} onClick={() => doBulkAction(action.id)}>
                        <Icon /> {actionLabel(action, i18n.language)}
                      </Button>
                    )
                  })}
                  {canDelete && (
                    <Button size="sm" variant="destructive" onClick={() => setConfirm([...selected])}>
                      <Trash2 /> {t('accounts.deleteSelected')}
                    </Button>
                  )}
                </div>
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
                {canSelect && (
                  <TableHead className="w-10 pl-4">
                    <Checkbox checked={allChecked ? true : someChecked ? 'indeterminate' : false} onCheckedChange={toggleAll} aria-label={t('accounts.selectAll')} />
                  </TableHead>
                )}
                <TableHead>{t('accounts.colAccount')}</TableHead>
                <TableHead>{t('accounts.colPassword')}</TableHead>
                <TableHead>{t('accounts.colType')}</TableHead>
                <TableHead>{t('accounts.colState')}</TableHead>
                <TableHead>{t('accounts.colValidity')}</TableHead>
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
                  const p = platformOf(platforms, a.platform)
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
                      {canSelect && (
                        <TableCell className="pl-4">
                          <Checkbox checked={isSel} onCheckedChange={() => toggle(a.id)} aria-label={a.email} />
                        </TableCell>
                      )}
                      <TableCell className="max-w-56">
                        <AccountCell account={a} platform={p} category={categoryName(a.category_id)} showPlatform={showPlatform} />
                      </TableCell>
                      <TableCell>
                        <PasswordCell account={a} onCopy={canReveal ? copyPassword : undefined} onCopyTotp={canReveal ? (id) => void copyTotp(id) : undefined} />
                      </TableCell>
                      <TableCell>
                        <PlanBadge type={typeOf(types, a.plan)} />
                      </TableCell>
                      <TableCell>
                        <StateBadge state={a.state} />
                      </TableCell>
                      <TableCell>
                        <ValidityBadge account={a} onMark={canWrite ? (validity) => patchAccount.mutate({ id: a.id, validity }) : undefined} />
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
                          {isTauri && p.url && (
                            <ActionButton label={t('accounts.track.openProfile')} onClick={() => void openProfile(a.id, p.url)}>
                              <Globe />
                            </ActionButton>
                          )}
                          {canWrite && (
                            <>
                              <ActionButton label={t('accounts.track.edit')} onClick={() => setEditing(a)}>
                                <Pencil />
                              </ActionButton>
                              {p.actions.map((action) => {
                                const Icon = actionIcon(action.id)
                                return (
                                  <ActionButton key={action.id} label={actionLabel(action, i18n.language)} onClick={() => void doAction(a.id, action.id)}>
                                    {running.has(`${a.id}:${action.id}`) ? <Loader2 className="animate-spin" /> : <Icon />}
                                  </ActionButton>
                                )
                              })}
                              <ActionButton label={t('accounts.logout')} onClick={() => logout.mutate(a.id)}>
                                <LogOut />
                              </ActionButton>
                            </>
                          )}
                          {a.lifecycle === 'paid' || !p.billing_url ? (
                            // empty slot keeps the icons lined up with the rows that still show it
                            <span aria-hidden className="size-8 shrink-0" />
                          ) : (
                            <ActionButton label={t('accounts.pay')} onClick={() => openExternal(p.billing_url)}>
                              <CreditCard />
                            </ActionButton>
                          )}
                          {p.url && (
                            <ActionButton label={t('accounts.openBrowser')} onClick={() => openExternal(p.url)}>
                              <AppWindowMac />
                            </ActionButton>
                          )}
                          {canDelete && (
                            <ActionButton danger label={t('accounts.delete')} onClick={() => setConfirm([a.id])}>
                              <Trash2 />
                            </ActionButton>
                          )}
                        </div>
                      </TableCell>
                    </motion.tr>
                  )
                })}
              </AnimatePresence>
            </TableBody>
          </Table>
        )}

        {!loading && visible.length > 0 && (
          <Pagination
            page={current}
            pageCount={pageCount}
            pageSize={pageSize}
            shown={pageRows.length}
            total={visible.length}
            onPage={setPage}
            onPageSize={(n) => {
              setPageSize(n)
              setPage(0)
            }}
          />
        )}
      </MotionCard>

      {transfer === 'import' && <ImportDialog platforms={platforms} initialPlatform={tab} onClose={() => setTransfer(null)} />}
      {editing && (
        <EditDialog
          title={editing === 'bulk' ? t('accounts.track.addTags') : editing.email}
          tags={editing === 'bulk' ? [] : editing.tags}
          note={editing === 'bulk' ? undefined : editing.note}
          categories={editCategories}
          categoryId={editing === 'bulk' ? undefined : editing.category_id}
          pending={patchAccount.isPending || bulkUpdate.isPending}
          onClose={() => setEditing(null)}
          onSubmit={saveEdit}
        />
      )}
      {transfer === 'export' && (
        <ExportDialog
          // the selection if there is one, otherwise the open tab
          count={selected.size || accounts.length}
          canExportSecrets={can('accounts.export_secrets')}
          pending={exportFile.isPending}
          onClose={() => setTransfer(null)}
          onSubmit={(format, include_secrets) =>
            exportFile.mutate(
              { format, include_secrets, ...(selected.size ? { ids: [...selected] } : tab === 'all' ? {} : { platform: tab }) },
              { onSuccess: () => setTransfer(null) },
            )
          }
        />
      )}
      {adding && (
        <AddDialog
          platforms={platforms}
          types={types}
          categories={categories}
          initial={tab}
          pending={create.isPending}
          onClose={() => setAdding(false)}
          onSubmit={(body) => create.mutate(body, { onSuccess: () => setAdding(false) })}
        />
      )}
      <DeleteDialog
        count={confirm?.length ?? 0}
        open={!!confirm}
        pending={remove.isPending}
        onCancel={() => setConfirm(null)}
        onConfirm={doDelete}
      />
    </div>
  )
}
