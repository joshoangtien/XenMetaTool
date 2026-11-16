import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Archive, Download, FileText, Loader2, Paperclip, Trash2, X } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Switch } from '@/shared/components/ui/switch'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { licenseLabel } from './lib'
import {
  DropZone,
  fileSize,
  money,
  num,
  Panel,
  SettingRow,
  shopApi,
  shopKeys,
  Textarea,
  ToneBadge,
  useConfirm,
  useShopMutation,
  type Product,
} from '@/modules/shop'

const MAX_FILE = 50 * 1024 * 1024
const MAX_TEXT_FILE = 8 * 1024 * 1024
const isZip = (f: File) => /\.zip$/i.test(f.name)
const invalidateAll = [shopKeys.products, shopKeys.categories, shopKeys.dashboard]

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border bg-muted/30 p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-muted-foreground">{hint}</div>}
    </div>
  )
}

function Section({ title, hint, actions, children }: { title: string; hint?: string; actions?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="grid gap-3 border-t pt-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{title}</h3>
        {actions}
      </div>
      {hint && <p className="-mt-1 text-xs text-muted-foreground">{hint}</p>}
      {children}
    </section>
  )
}

/** Nội dung giao / gửi kèm + file giao kèm (sản phẩm kho & nội dung số). */
function DeliverySection({ p, confirm }: { p: Product; confirm: ReturnType<typeof useConfirm>[0] }) {
  const { t } = useTranslation()
  const digital = p.delivery_type === 'digital'
  const [note, setNote] = useState(p.delivery_note ?? '')
  const saveNote = useShopMutation((v: string) => shopApi.updateProduct(p.id, { delivery_note: v }), { invalidate: invalidateAll, success: t('shop.common.saved') })
  const uploadFile = useShopMutation((f: File) => shopApi.uploadProductFile(p.id, f), { invalidate: invalidateAll, success: (_, f) => t('shop.catalog.uploaded', { name: f.name }) })
  const removeFile = useShopMutation(() => shopApi.deleteProductFile(p.id), { invalidate: invalidateAll, success: t('shop.common.deleted') })
  const notify = useShopMutation(() => shopApi.notifyBuyers(p.id), { success: (r) => t('shop.common.queued', { count: r.queued }) })
  const pick = (files: File[]) => {
    const f = files[0]
    if (!f) return
    if (f.size > MAX_FILE) return void toast.error(t('shop.catalog.fileTooBig'))
    uploadFile.mutate(f)
  }
  const ext = (p.file_name ?? '').split('.').pop()?.slice(0, 4) || 'file'

  return (
    <Section title={digital ? t('shop.catalog.deliveryNote') : t('shop.catalog.deliveryNoteExtra')} hint={digital ? t('shop.catalog.deliveryNoteHint') : t('shop.catalog.deliveryNoteExtraHint')}>
      <Textarea maxLength={3500} className="min-h-28" placeholder={t('shop.catalog.deliveryNotePlaceholder')} value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="flex justify-end">
        <Button variant="outline" size="sm" disabled={saveNote.isPending || note === (p.delivery_note ?? '')} onClick={() => saveNote.mutate(note)}>
          {t('shop.common.save')}
        </Button>
      </div>

      <div className="text-sm font-medium">{t('shop.catalog.file')}</div>
      {uploadFile.isPending ? (
        <div className="flex items-center gap-3 rounded-xl border p-3 text-sm">
          <Loader2 className="size-4 animate-spin text-muted-foreground" />
          <span className="min-w-0 truncate">{uploadFile.variables?.name}</span>
          <span className="ml-auto text-xs text-muted-foreground">{t('shop.catalog.uploading')}</span>
        </div>
      ) : p.file_name ? (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border p-3">
          <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-primary/10 font-mono text-[11px] font-semibold text-primary uppercase">{ext}</div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium" title={p.file_name}>
              {p.file_name}
            </div>
            <div className="text-xs text-muted-foreground">{fileSize(p.file_size)}</div>
          </div>
          <div className="flex gap-1">
            <Button variant="ghost" size="icon" aria-label={t('shop.common.download')} title={t('shop.common.download')} onClick={() => shopApi.downloadProductFile(p).catch((e: Error) => toast.error(e.message))}>
              <Download />
            </Button>
            <Button variant="ghost" size="icon" asChild aria-label={t('shop.catalog.replaceFile')} title={t('shop.catalog.replaceFile')}>
              <label className="cursor-pointer">
                <Paperclip />
                <input
                  type="file"
                  hidden
                  onChange={(e) => {
                    pick([...(e.target.files ?? [])])
                    e.target.value = ''
                  }}
                />
              </label>
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="text-destructive hover:text-destructive"
              aria-label={t('shop.catalog.deleteFile')}
              title={t('shop.catalog.deleteFile')}
              onClick={async () => {
                if (await confirm({ title: t('shop.catalog.deleteFile'), message: t('shop.catalog.deleteFileMsg', { name: p.file_name }), confirmText: t('shop.common.delete'), danger: true }))
                  removeFile.mutate(undefined)
              }}
            >
              <Trash2 />
            </Button>
          </div>
        </div>
      ) : (
        <DropZone onFiles={pick} title={t('shop.catalog.fileDrop')} hint={t('shop.catalog.fileDropHint')} />
      )}
      {digital && (
        <div className="flex justify-end">
          <Button
            variant="outline"
            size="sm"
            disabled={notify.isPending}
            onClick={async () => {
              if (await confirm({ title: t('shop.catalog.notifyBuyers'), message: t('shop.catalog.notifyBuyersMsg', { name: p.name }), confirmText: t('shop.common.send') })) notify.mutate(undefined)
            }}
          >
            {t('shop.catalog.notifyBuyers')}
          </Button>
        </div>
      )}
    </Section>
  )
}

/** Nhập hàng: dán/kéo .txt (mỗi dòng 1 item) hoặc zip/nhiều file (mỗi file 1 item). */
function ImportSection({ p, confirm }: { p: Product; confirm: ReturnType<typeof useConfirm>[0] }) {
  const { t } = useTranslation()
  const [mode, setMode] = useState<'lines' | 'files'>('lines')
  const [text, setText] = useState('')
  const [picked, setPicked] = useState<File[]>([])
  const [dedupe, setDedupe] = useState(true)
  const lines = text.split(/\r?\n/).filter((l) => l.trim()).length
  const bytes = picked.reduce((s, f) => s + f.size, 0)

  const inv = [...invalidateAll, ['shop', 'stock', p.id]]
  const addLines = useShopMutation(() => shopApi.addStock(p.id, text, dedupe), {
    invalidate: inv,
    success: (r) => t('shop.catalog.added', { added: num(r.added), stock: num(r.stock) }),
    onSuccess: () => setText(''),
  })
  const addFiles = useShopMutation(() => shopApi.addStockFiles(p.id, picked, dedupe), {
    invalidate: inv,
    success: (r) => t('shop.catalog.addedFiles', { added: num(r.added), skipped: num(r.skipped), stock: num(r.stock) }),
    onSuccess: () => setPicked([]),
  })
  const clear = useShopMutation(() => shopApi.clearStock(p.id), { invalidate: inv, success: (r) => t('shop.catalog.removed', { count: r.removed }) })
  const busy = addLines.isPending || addFiles.isPending

  const pickFiles = (files: File[]) => {
    setPicked((o) => [...o, ...files])
    setMode('files')
  }
  const readText = async (files: File[]) => {
    if (files.some(isZip)) return pickFiles(files) // zip luôn là hàng dạng file
    const f = files[0]
    if (f.size > MAX_TEXT_FILE) return void toast.error(t('shop.catalog.fileTooLarge'))
    const content = await f.text()
    setText((o) => (o ? `${o.trimEnd()}\n` : '') + content)
    toast.info(t('shop.catalog.readFile', { name: f.name }))
  }

  return (
    <Section
      title={t('shop.catalog.importStock')}
      actions={
        <Tabs value={mode} onValueChange={(v) => setMode(v as typeof mode)}>
          <TabsList>
            <TabsTrigger value="lines">
              <FileText /> {t('shop.catalog.modeLines')}
            </TabsTrigger>
            <TabsTrigger value="files">
              <Archive /> {t('shop.catalog.modeFiles')}
            </TabsTrigger>
          </TabsList>
        </Tabs>
      }
    >
      {mode === 'lines' ? (
        <>
          <DropZone onFiles={readText} accept=".txt,.csv,.zip,text/plain" title={t('shop.catalog.linesDrop')} />
          <Textarea className="min-h-32 font-mono text-xs" placeholder={t('shop.catalog.linesPlaceholder')} value={text} onChange={(e) => setText(e.target.value)} />
        </>
      ) : (
        <>
          <DropZone onFiles={pickFiles} multiple accept=".zip,.txt,.json,application/zip,text/plain" title={t('shop.catalog.filesDrop')} hint={t('shop.catalog.filesDropHint')} disabled={busy} />
          {picked.length > 0 && (
            <ul className="divide-y rounded-xl border">
              {picked.map((f, i) => (
                <li key={`${f.name}-${i}`} className="flex items-center gap-2 px-3 py-2 text-sm">
                  {isZip(f) ? <Archive className="size-4 shrink-0 text-muted-foreground" /> : <Paperclip className="size-4 shrink-0 text-muted-foreground" />}
                  <span className="min-w-0 truncate">{f.name}</span>
                  <span className="shrink-0 text-xs text-muted-foreground">{fileSize(f.size)}</span>
                  <Button variant="ghost" size="icon" className="ml-auto size-7" disabled={busy} aria-label={t('shop.catalog.remove')} onClick={() => setPicked((o) => o.filter((_, j) => j !== i))}>
                    <X />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-xs text-muted-foreground tabular-nums">
          {mode === 'lines' ? t('shop.catalog.lineCount', { count: lines }) : picked.length ? t('shop.catalog.fileCount', { count: picked.length, size: fileSize(bytes) }) : t('shop.catalog.noFiles')}
        </span>
        <label className="flex items-center gap-2 text-sm">
          <Checkbox checked={dedupe} onCheckedChange={(v) => setDedupe(v === true)} /> {t('shop.catalog.dedupe')}
        </label>
        <div className="ml-auto flex gap-2">
          <Button
            variant="ghost"
            size="sm"
            className="text-destructive hover:text-destructive"
            disabled={clear.isPending || p.stock === 0}
            onClick={async () => {
              if (await confirm({ title: t('shop.catalog.clearStock'), message: t('shop.catalog.clearStockMsg', { name: p.name }), confirmText: t('shop.common.delete'), danger: true }))
                clear.mutate(undefined)
            }}
          >
            {t('shop.catalog.clearStock')}
          </Button>
          <Button
            size="sm"
            disabled={busy || (mode === 'lines' ? !lines : !picked.length)}
            onClick={() => (mode === 'lines' ? addLines.mutate(undefined) : addFiles.mutate(undefined))}
          >
            {busy && <Loader2 className="animate-spin" />} {t('shop.catalog.addStock')}
          </Button>
        </div>
      </div>
    </Section>
  )
}

function StockList({ p }: { p: Product }) {
  const { t } = useTranslation()
  const [status, setStatus] = useState<'available' | 'sold'>('available')
  const { data: items, isPending } = useQuery({ queryKey: shopKeys.stock(p.id, status), queryFn: () => shopApi.stock(p.id, status) })
  const remove = useShopMutation(shopApi.deleteStockItem, { invalidate: [...invalidateAll, ['shop', 'stock', p.id]] })

  return (
    <Section
      title={t('shop.catalog.viewStock')}
      actions={
        <Tabs value={status} onValueChange={(v) => setStatus(v as typeof status)}>
          <TabsList>
            <TabsTrigger value="available">{t('shop.catalog.available')}</TabsTrigger>
            <TabsTrigger value="sold">{t('shop.catalog.sold')}</TabsTrigger>
          </TabsList>
        </Tabs>
      }
    >
      {isPending ? (
        <div className="py-4 text-center text-sm text-muted-foreground">…</div>
      ) : !items?.length ? (
        <div className="py-4 text-center text-sm text-muted-foreground">{t('shop.catalog.stockEmpty')}</div>
      ) : (
        <ul className="max-h-80 divide-y overflow-y-auto rounded-xl border">
          {items.map((i) => (
            <li key={i.id} className="flex items-center gap-2 px-3 py-1.5">
              <span className="min-w-0 flex-1 truncate font-mono text-xs" title={i.content}>
                {i.content}
              </span>
              {i.is_file && (
                <Button variant="ghost" size="icon" className="size-7" aria-label={t('shop.common.download')} onClick={() => shopApi.downloadStockItem(i.id).catch((e: Error) => toast.error(e.message))}>
                  <Download />
                </Button>
              )}
              {status === 'available' ? (
                <Button variant="ghost" size="icon" className="size-7 text-destructive hover:text-destructive" aria-label={t('shop.common.delete')} disabled={remove.isPending} onClick={() => remove.mutate(i.id)}>
                  <Trash2 />
                </Button>
              ) : (
                <span className="shrink-0 font-mono text-[11px] text-muted-foreground">{i.order_id ? t('shop.catalog.order', { id: i.order_id }) : '—'}</span>
              )}
            </li>
          ))}
          {items.length === 100 && <li className="px-3 py-2 text-center text-xs text-muted-foreground">{t('shop.catalog.latest100')}</li>}
        </ul>
      )}
    </Section>
  )
}

export function ProductPanel({ product: p, onClose, onEdit }: { product: Product; onClose: () => void; onEdit: () => void }) {
  const { t } = useTranslation()
  const [confirm, confirmUi] = useConfirm()
  const isStock = p.delivery_type === 'stock'
  const isDigital = p.delivery_type === 'digital'
  const isLicense = p.delivery_type === 'license'
  const patch = useShopMutation((b: Partial<Product>) => shopApi.updateProduct(p.id, b), { invalidate: invalidateAll })
  const remove = useShopMutation(() => shopApi.deleteProduct(p.id), { invalidate: invalidateAll, success: t('shop.common.deleted'), onSuccess: onClose })

  return (
    <Panel
      open
      wide
      onClose={onClose}
      title={p.name}
      description={p.category ?? t('shop.catalog.uncategorized')}
      footer={
        <>
          <Button
            variant="ghost"
            className="mr-auto text-destructive hover:text-destructive"
            disabled={remove.isPending}
            onClick={async () => {
              if (await confirm({ title: t('shop.catalog.deleteProduct'), message: t('shop.catalog.deleteProductMsg', { name: p.name, stock: num(p.stock) }), confirmText: t('shop.common.delete'), danger: true }))
                remove.mutate(undefined)
            }}
          >
            {t('shop.common.delete')}
          </Button>
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
          <Button onClick={onEdit}>{t('shop.common.edit')}</Button>
        </>
      }
    >
      <div className="grid gap-5">
        <div className="grid grid-cols-2 gap-3">
          <Stat label={t('shop.catalog.priceLabel')} value={money(p.price)} hint={p.warranty_unit !== 'none' ? t('shop.catalog.warrantyShort', { label: p.warranty_label }) : undefined} />
          <Stat
            label={isStock ? t('shop.catalog.stockLabel') : t(`shop.catalog.delivery.${p.delivery_type}`)}
            value={isStock ? num(p.stock) : isDigital || isLicense ? '∞' : t('shop.catalog.manualBadge')}
            hint={
              isLicense
                ? `${licenseLabel(t, p)} · ${t('shop.catalog.soldOnly', { sold: num(p.sold) })}`
                : t('shop.catalog.soldOnly', { sold: num(p.sold) })
            }
          />
        </div>
        <div className="divide-y rounded-xl border px-4">
          <SettingRow title={t('shop.catalog.onSale')} hint={t('shop.catalog.onSaleHint')} control={<Switch checked={p.is_active} disabled={patch.isPending} onCheckedChange={(v) => patch.mutate({ is_active: v })} />} />
          <SettingRow title={t('shop.catalog.pin')} hint={t('shop.catalog.pinHint')} control={<Switch checked={p.is_pinned} disabled={patch.isPending} onCheckedChange={(v) => patch.mutate({ is_pinned: v })} />} />
        </div>
        {isLicense && <p className="rounded-xl border bg-muted/30 p-3 text-xs text-muted-foreground">{t('shop.catalog.licenseHint')}</p>}
        {(isStock || isDigital || isLicense) && <DeliverySection key={`d${p.id}`} p={p} confirm={confirm} />}
        {isStock && (
          <>
            <ImportSection p={p} confirm={confirm} />
            <StockList p={p} />
          </>
        )}
        {p.delivery_type === 'manual' && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <ToneBadge tone="muted">{t('shop.catalog.manualBadge')}</ToneBadge> {t('shop.catalog.manualHint')}
          </p>
        )}
      </div>
      {confirmUi}
    </Panel>
  )
}
