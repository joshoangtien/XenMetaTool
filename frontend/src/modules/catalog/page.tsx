import { useState, type FormEvent, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { FolderTree, Loader2, Pencil, Plus, Trash2, Zap } from 'lucide-react'
import { ApiError } from '@/core/api'
import { describeError } from '@/core/i18n/errors'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { EmptyState, item, PageHeader } from '@/shared/components'
import { catalogApi, catalogKeys } from './api'
import { isValidKey, isWebUrl, keyFromLabel, nextPosition } from './lib'
import { CREDENTIAL_KINDS, type CategoryRow, type PlatformBody, type PlatformRow, type TypeBody, type TypeRow } from './types'

const MotionCard = motion.create(Card)
const DEFAULT_COLOR = '#8b5cf6'

function useSave<T>(fn: (b: T) => Promise<unknown>, onDone?: () => void) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      toast.success(t('catalog.saved'))
      onDone?.()
      return qc.invalidateQueries({ queryKey: catalogKeys.all })
    },
    onError: (e) => {
      const known = e instanceof ApiError && e.code === 'catalog_exists' ? t('catalog.exists') : describeError(e)
      toast.error(t('common.error'), { description: known })
    },
  })
}

function useRemove(fn: (key: string) => Promise<unknown>, onDone: () => void) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      toast.success(t('catalog.deleted'))
      onDone()
      return qc.invalidateQueries({ queryKey: catalogKeys.all })
    },
    onError: (e) => {
      const known = e instanceof ApiError && e.code === 'catalog_in_use' ? t('catalog.inUse') : describeError(e)
      toast.error(t('common.error'), { description: known })
    },
  })
}

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}

function ColorDot({ color }: { color: string }) {
  return <span aria-hidden className="inline-block size-3 rounded-full" style={{ backgroundColor: color }} />
}

function FormDialog({ title, pending, disabled, onClose, onSubmit, children }: { title: string; pending: boolean; disabled?: boolean; onClose: () => void; onSubmit: () => void; children: ReactNode }) {
  const { t } = useTranslation()
  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit()
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto rounded-2xl sm:max-w-md">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription className="sr-only">{title}</DialogDescription>
          </DialogHeader>
          {children}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t('catalog.cancel')}
            </Button>
            <Button type="submit" disabled={pending || disabled}>
              {pending && <Loader2 className="animate-spin" />} {t('catalog.save')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function KeyLabelColor({ form, set, isNew, prefix }: { form: { key: string; label: string; color: string }; set: (patch: Partial<{ key: string; label: string; color: string }>) => void; isNew: boolean; prefix: string }) {
  const { t } = useTranslation()
  const [keyEdited, setKeyEdited] = useState(false)
  return (
    <>
      <Field id={`${prefix}-label`} label={t('catalog.name')}>
        <Input
          id={`${prefix}-label`}
          required
          maxLength={60}
          value={form.label}
          onChange={(e) => set({ label: e.target.value, ...(isNew && !keyEdited ? { key: keyFromLabel(e.target.value) } : {}) })}
          className="rounded-xl"
        />
      </Field>
      <div className="grid grid-cols-[1fr_auto] gap-3">
        <Field id={`${prefix}-key`} label={t('catalog.key')} hint={isNew ? t('catalog.keyHint') : undefined}>
          <Input
            id={`${prefix}-key`}
            required
            disabled={!isNew}
            maxLength={40}
            value={form.key}
            onChange={(e) => {
              setKeyEdited(true)
              set({ key: e.target.value })
            }}
            className="rounded-xl font-mono text-xs"
          />
        </Field>
        <Field id={`${prefix}-color`} label={t('catalog.color')}>
          <input id={`${prefix}-color`} type="color" value={form.color} onChange={(e) => set({ color: e.target.value })} className="h-9 w-14 cursor-pointer rounded-xl border bg-transparent p-1" />
        </Field>
      </div>
    </>
  )
}

function PlatformDialog({ initial, isNew, onClose }: { initial: PlatformBody; isNew: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(initial)
  const save = useSave<PlatformBody>(isNew ? catalogApi.createPlatform : catalogApi.updatePlatform, onClose)
  const set = (patch: Partial<PlatformBody>) => setForm({ ...form, ...patch })
  const urlsOk = isWebUrl(form.url) && isWebUrl(form.billing_url)
  const toggle = (kind: string, on: boolean) => set({ credentials: on ? [...form.credentials, kind] : form.credentials.filter((k) => k !== kind) })

  return (
    <FormDialog title={t(isNew ? 'catalog.add' : 'catalog.edit')} pending={save.isPending} disabled={!isValidKey(form.key) || !urlsOk} onClose={onClose} onSubmit={() => save.mutate(form)}>
      <KeyLabelColor form={form} set={set} isNew={isNew} prefix="p" />
      <Field id="p-url" label={t('catalog.url')}>
        <Input id="p-url" value={form.url} maxLength={500} onChange={(e) => set({ url: e.target.value })} className="rounded-xl" />
      </Field>
      <Field id="p-billing" label={t('catalog.billingUrl')} hint={urlsOk ? undefined : t('catalog.badUrl')}>
        <Input id="p-billing" value={form.billing_url} maxLength={500} onChange={(e) => set({ billing_url: e.target.value })} className="rounded-xl" />
      </Field>
      <fieldset className="grid gap-2">
        <legend className="mb-2 text-sm font-medium">{t('catalog.credentials')}</legend>
        <div className="grid grid-cols-2 gap-2">
          {CREDENTIAL_KINDS.map((kind) => (
            <label key={kind} className="flex items-center gap-2 text-sm">
              <Checkbox checked={form.credentials.includes(kind)} onCheckedChange={(v) => toggle(kind, v === true)} />
              {t(`accounts.cred.${kind}`)}
            </label>
          ))}
        </div>
      </fieldset>
      <Field id="p-pos" label={t('catalog.position')}>
        <Input id="p-pos" type="number" min={0} value={form.position} onChange={(e) => set({ position: Number(e.target.value) || 0 })} className="w-28 rounded-xl" />
      </Field>
    </FormDialog>
  )
}

function TypeDialog({ initial, isNew, onClose }: { initial: TypeBody; isNew: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(initial)
  const save = useSave<TypeBody>(isNew ? catalogApi.createType : catalogApi.updateType, onClose)
  const set = (patch: Partial<TypeBody>) => setForm({ ...form, ...patch })
  return (
    <FormDialog title={t(isNew ? 'catalog.add' : 'catalog.edit')} pending={save.isPending} disabled={!isValidKey(form.key)} onClose={onClose} onSubmit={() => save.mutate(form)}>
      <KeyLabelColor form={form} set={set} isNew={isNew} prefix="t" />
      <Field id="t-pos" label={t('catalog.position')}>
        <Input id="t-pos" type="number" min={0} value={form.position} onChange={(e) => set({ position: Number(e.target.value) || 0 })} className="w-28 rounded-xl" />
      </Field>
    </FormDialog>
  )
}

function CategoryDialog({ initial, onClose }: { initial: Omit<CategoryRow, 'id'> & { id?: string }; onClose: () => void }) {
  const { t } = useTranslation()
  const [name, setName] = useState(initial.name)
  const [position, setPosition] = useState(initial.position)
  const save = useSave<{ id?: string; platform: string; name: string; position: number }>(
    ({ id, ...b }) => (id ? catalogApi.updateCategory({ id, ...b }) : catalogApi.createCategory(b)),
    onClose,
  )
  return (
    <FormDialog title={t(initial.id ? 'catalog.edit' : 'catalog.add')} pending={save.isPending} onClose={onClose} onSubmit={() => save.mutate({ ...initial, name, position })}>
      <Field id="c-name" label={t('catalog.name')}>
        <Input id="c-name" required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} className="rounded-xl" />
      </Field>
      <Field id="c-pos" label={t('catalog.position')}>
        <Input id="c-pos" type="number" min={0} value={position} onChange={(e) => setPosition(Number(e.target.value) || 0)} className="w-28 rounded-xl" />
      </Field>
    </FormDialog>
  )
}

function ConfirmDelete({ name, hint, pending, onClose, onConfirm }: { name: string; hint: string; pending: boolean; onClose: () => void; onConfirm: () => void }) {
  const { t } = useTranslation()
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t('catalog.confirmDelete', { name })}</DialogTitle>
          <DialogDescription>{hint}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t('catalog.cancel')}
          </Button>
          <Button variant="destructive" disabled={pending} onClick={onConfirm}>
            <Trash2 /> {t('catalog.delete')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function RowActions({ onEdit, onDelete }: { onEdit: () => void; onDelete: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="flex justify-end gap-0.5">
      <Button variant="ghost" size="icon-sm" aria-label={t('catalog.edit')} onClick={onEdit}>
        <Pencil />
      </Button>
      <Button variant="ghost" size="icon-sm" aria-label={t('catalog.delete')} className="hover:bg-destructive/10 hover:text-destructive" onClick={onDelete}>
        <Trash2 />
      </Button>
    </div>
  )
}

type Tab = 'platforms' | 'types' | 'categories'
type Editing = { kind: 'platform'; row: PlatformBody; isNew: boolean } | { kind: 'type'; row: TypeBody; isNew: boolean } | { kind: 'category'; row: Omit<CategoryRow, 'id'> & { id?: string } }
type Deleting = { kind: 'platform' | 'type' | 'category'; id: string; name: string }

const bodyOf = (p: PlatformRow, position: number): PlatformBody => ({ key: p.key, label: p.label, color: p.color, url: p.url, billing_url: p.billing_url, credentials: p.credentials, position })

export default function CatalogPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<Tab>('platforms')
  const [editing, setEditing] = useState<Editing | null>(null)
  const [deleting, setDeleting] = useState<Deleting | null>(null)
  const [platformKey, setPlatformKey] = useState('')
  const platforms = useQuery({ queryKey: catalogKeys.platforms(), queryFn: catalogApi.platforms })
  const catalog = useQuery({ queryKey: catalogKeys.read(), queryFn: catalogApi.read })
  const platformRows = platforms.data ?? []
  const typeRows = catalog.data?.types ?? []
  const current = platformKey || platformRows[0]?.key || ''
  const categoryRows: CategoryRow[] = (catalog.data?.categories ?? []).filter((c) => c.platform === current)
  const loading = platforms.isPending || catalog.isPending

  const remove = useRemove((id) => {
    if (deleting?.kind === 'platform') return catalogApi.deletePlatform(id)
    if (deleting?.kind === 'type') return catalogApi.deleteType(id)
    return catalogApi.deleteCategory(id)
  }, () => setDeleting(null))

  const add = () => {
    if (tab === 'platforms') setEditing({ kind: 'platform', isNew: true, row: { key: '', label: '', color: DEFAULT_COLOR, url: '', billing_url: '', credentials: ['password', 'totp_secret'], position: nextPosition(platformRows) } })
    else if (tab === 'types') setEditing({ kind: 'type', isNew: true, row: { key: '', label: '', color: DEFAULT_COLOR, position: nextPosition(typeRows) } })
    else setEditing({ kind: 'category', row: { platform: current, name: '', position: nextPosition(categoryRows) } })
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader
        title={t('catalog.title')}
        description={t('catalog.subtitle')}
        actions={
          <Button onClick={add} disabled={tab === 'categories' && !current} className="rounded-xl">
            <Plus /> {t('catalog.add')}
          </Button>
        }
      />
      <MotionCard variants={item} className="gap-0 overflow-hidden rounded-2xl py-0 shadow-soft">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
          <Tabs value={tab} onValueChange={(v) => setTab(v as Tab)}>
            <TabsList className="h-9">
              <TabsTrigger value="platforms" className="px-3 text-xs">{t('catalog.platforms')}</TabsTrigger>
              <TabsTrigger value="types" className="px-3 text-xs">{t('catalog.types')}</TabsTrigger>
              <TabsTrigger value="categories" className="px-3 text-xs">{t('catalog.categories')}</TabsTrigger>
            </TabsList>
          </Tabs>
          {tab === 'categories' && (
            <Select value={current} onValueChange={setPlatformKey}>
              <SelectTrigger aria-label={t('catalog.platform')} className="h-9 w-48 rounded-xl text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {platformRows.map((p) => (
                  <SelectItem key={p.key} value={p.key}>
                    {p.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        </div>

        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full rounded-lg" />
            ))}
          </div>
        ) : tab === 'platforms' ? (
          platformRows.length === 0 ? (
            <EmptyState icon={FolderTree} title={t('catalog.empty')} />
          ) : (
            <Table>
              <TableHeader className="bg-muted/40">
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-4">{t('catalog.name')}</TableHead>
                  <TableHead>{t('catalog.key')}</TableHead>
                  <TableHead>{t('catalog.credentials')}</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {platformRows.map((p, i) => (
                  <TableRow key={p.key}>
                    <TableCell className="pl-4">
                      <span className="flex items-center gap-2 font-medium">
                        <ColorDot color={p.color} /> {p.label}
                        {p.actions.length > 0 && (
                          <Badge variant="outline" className="gap-1 text-[10px] text-primary">
                            <Zap /> {t('catalog.hasPlugin')}
                          </Badge>
                        )}
                      </span>
                    </TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">{p.key}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{p.credentials.length}</TableCell>
                    <TableCell className="pr-4">
                      <RowActions onEdit={() => setEditing({ kind: 'platform', isNew: false, row: bodyOf(p, i) })} onDelete={() => setDeleting({ kind: 'platform', id: p.key, name: p.label })} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )
        ) : tab === 'types' ? (
          typeRows.length === 0 ? (
            <EmptyState icon={FolderTree} title={t('catalog.empty')} />
          ) : (
            <Table>
              <TableHeader className="bg-muted/40">
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-4">{t('catalog.name')}</TableHead>
                  <TableHead>{t('catalog.key')}</TableHead>
                  <TableHead>{t('catalog.position')}</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {typeRows.map((row: TypeRow) => (
                  <TableRow key={row.key}>
                    <TableCell className="pl-4">
                      <span className="flex items-center gap-2 font-medium">
                        <ColorDot color={row.color} /> {row.label}
                      </span>
                    </TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">{row.key}</TableCell>
                    <TableCell className="text-xs text-muted-foreground tabular-nums">{row.position}</TableCell>
                    <TableCell className="pr-4">
                      <RowActions onEdit={() => setEditing({ kind: 'type', isNew: false, row })} onDelete={() => setDeleting({ kind: 'type', id: row.key, name: row.label })} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )
        ) : categoryRows.length === 0 ? (
          <EmptyState icon={FolderTree} title={t('catalog.emptyCategories')} />
        ) : (
          <Table>
            <TableHeader className="bg-muted/40">
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-4">{t('catalog.name')}</TableHead>
                <TableHead>{t('catalog.position')}</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {categoryRows.map((row) => (
                <TableRow key={row.id}>
                  <TableCell className="pl-4 font-medium">{row.name}</TableCell>
                  <TableCell className="text-xs text-muted-foreground tabular-nums">{row.position}</TableCell>
                  <TableCell className="pr-4">
                    <RowActions onEdit={() => setEditing({ kind: 'category', row })} onDelete={() => setDeleting({ kind: 'category', id: row.id, name: row.name })} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </MotionCard>

      {editing?.kind === 'platform' && <PlatformDialog initial={editing.row} isNew={editing.isNew} onClose={() => setEditing(null)} />}
      {editing?.kind === 'type' && <TypeDialog initial={editing.row} isNew={editing.isNew} onClose={() => setEditing(null)} />}
      {editing?.kind === 'category' && <CategoryDialog initial={editing.row} onClose={() => setEditing(null)} />}
      {deleting && (
        <ConfirmDelete
          name={deleting.name}
          hint={deleting.kind === 'category' ? t('catalog.confirmCategory') : t('catalog.confirmOther')}
          pending={remove.isPending}
          onClose={() => setDeleting(null)}
          onConfirm={() => remove.mutate(deleting.id)}
        />
      )}
    </div>
  )
}
