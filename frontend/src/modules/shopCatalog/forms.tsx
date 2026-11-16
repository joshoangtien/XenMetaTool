import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Switch } from '@/shared/components/ui/switch'
import {
  Field,
  money,
  Panel,
  SettingRow,
  shopApi,
  shopKeys,
  Textarea,
  useConfirm,
  useShopMutation,
  type ButtonStyle,
  type Category,
  type DeliveryType,
  type Product,
  type ProductInput,
  type ShopLayout,
  type WarrantyUnit,
} from '@/modules/shop'
import { iconLabel } from './lib'
import { cn } from '@/shared/lib/utils'

const NONE = '__none__' // Radix Select không giữ được giá trị rỗng
const STYLES = ['', 'primary', 'success', 'danger'] as const
const UNITS: WarrantyUnit[] = ['none', 'hour', 'day', 'month', 'year', 'lifetime']
const DELIVERY: DeliveryType[] = ['stock', 'manual', 'digital', 'license']

function IconFields({ icon, style, onIcon, onStyle }: { icon: string; style: ButtonStyle; onIcon: (v: string) => void; onStyle: (v: ButtonStyle) => void }) {
  const { t } = useTranslation()
  return (
    <>
      <Field label={t('shop.catalog.icon')} hint={t('shop.catalog.iconHint')}>
        <Input value={icon} maxLength={32} placeholder="🎬" onChange={(e) => onIcon(e.target.value)} />
      </Field>
      <Field label={t('shop.catalog.buttonStyle')}>
        <Select value={style || NONE} onValueChange={(v) => onStyle(v === NONE ? '' : (v as ButtonStyle))}>
          <SelectTrigger className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {STYLES.map((s) => (
              <SelectItem key={s || NONE} value={s || NONE}>
                {t(`shop.catalog.styles.${s || 'default'}`)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
    </>
  )
}

export function CategoryForm({ category, onClose, onDeleted }: { category: Category | null; onClose: () => void; onDeleted: (id: number) => void }) {
  const { t } = useTranslation()
  const [confirm, confirmUi] = useConfirm()
  const [f, setF] = useState({
    name: category?.name ?? '',
    sort_order: category?.sort_order ?? 0,
    is_active: category?.is_active ?? true,
    icon: category?.icon ?? '',
    button_style: (category?.button_style ?? '') as ButtonStyle,
  })
  const invalidate = [shopKeys.categories, shopKeys.products]
  const save = useShopMutation((b: typeof f) => (category ? shopApi.updateCategory(category.id, b) : shopApi.createCategory(b)), {
    invalidate,
    success: t('shop.common.saved'),
    onSuccess: onClose,
  })
  const remove = useShopMutation(() => shopApi.deleteCategory(category!.id), {
    invalidate,
    success: t('shop.common.deleted'),
    onSuccess: () => {
      onDeleted(category!.id)
      onClose()
    },
  })
  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    if (f.name.trim()) save.mutate({ ...f, name: f.name.trim() })
  }

  return (
    <Panel
      open
      onClose={onClose}
      title={category ? t('shop.catalog.editCategory') : t('shop.catalog.newCategory')}
      footer={
        <>
          {category && (
            <Button
              variant="ghost"
              className="mr-auto text-destructive hover:text-destructive"
              disabled={remove.isPending}
              onClick={async () => {
                const ok = await confirm({
                  title: t('shop.catalog.deleteCategory'),
                  message: t('shop.catalog.deleteCategoryMsg', { name: category.name, count: category.products }),
                  confirmText: t('shop.common.delete'),
                  danger: true,
                })
                if (ok) remove.mutate(undefined)
              }}
            >
              {t('shop.common.delete')}
            </Button>
          )}
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
          <Button onClick={() => submit()} disabled={save.isPending || !f.name.trim()}>
            {category ? t('shop.common.save') : t('shop.common.add')}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <Field label={t('shop.catalog.categoryName')} className="sm:col-span-2">
          <Input required maxLength={128} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        </Field>
        <Field label={t('shop.catalog.sortOrder')}>
          <Input type="number" value={f.sort_order} onChange={(e) => setF({ ...f, sort_order: Number(e.target.value) })} />
        </Field>
        <div className="flex items-end">
          <SettingRow title={t('shop.catalog.visible')} control={<Switch checked={f.is_active} onCheckedChange={(v) => setF({ ...f, is_active: v })} />} />
        </div>
        <IconFields icon={f.icon} style={f.button_style} onIcon={(icon) => setF({ ...f, icon })} onStyle={(button_style) => setF({ ...f, button_style })} />
        <button type="submit" hidden />
      </form>
      {confirmUi}
    </Panel>
  )
}

type ProductDraft = Required<Pick<ProductInput, 'name' | 'price' | 'delivery_type' | 'min_qty' | 'max_qty' | 'sort_order' | 'description' | 'is_active' | 'warranty_unit' | 'warranty_value' | 'once_per_user' | 'is_pinned' | 'button_style'>> & {
  category_id: number | null
  icon: string
  license_plan: string | null
  /** chuỗi để ô nhập để trống được (= trọn đời) */
  license_days: string
}

export function ProductForm({
  product,
  categories,
  defaults,
  onClose,
  onSaved,
}: {
  product: Product | null
  categories: Category[]
  defaults?: { category_id?: number | null; is_pinned?: boolean }
  onClose: () => void
  onSaved: (p: Product) => void
}) {
  const { t } = useTranslation()
  const [f, setF] = useState<ProductDraft>({
    name: product?.name ?? '',
    category_id: product ? product.category_id : (defaults?.category_id ?? null),
    price: product?.price ?? 0,
    delivery_type: product?.delivery_type ?? 'stock',
    min_qty: product?.min_qty ?? 1,
    max_qty: product?.max_qty ?? 100,
    sort_order: product?.sort_order ?? 0,
    description: product?.description ?? '',
    is_active: product?.is_active ?? true,
    warranty_unit: product?.warranty_unit ?? 'none',
    warranty_value: product?.warranty_value || 1,
    once_per_user: product?.once_per_user ?? false,
    is_pinned: product?.is_pinned ?? defaults?.is_pinned ?? false,
    icon: product?.icon ?? '',
    button_style: product?.button_style ?? '',
    license_plan: product?.license_plan ?? null,
    license_days: product?.license_days != null ? String(product.license_days) : '30',
  })
  const isLicense = f.delivery_type === 'license'
  const { data: plans = [] } = useQuery({ queryKey: ['shop', 'license-plans'], queryFn: shopApi.licensePlans, enabled: isLicense })
  const set = <K extends keyof ProductDraft>(k: K, v: ProductDraft[K]) => setF((o) => ({ ...o, [k]: v }))
  const save = useShopMutation((b: ProductInput) => (product ? shopApi.updateProduct(product.id, b) : shopApi.createProduct(b)), {
    invalidate: [shopKeys.products, shopKeys.categories, shopKeys.dashboard],
    success: t('shop.common.saved'),
    onSuccess: onSaved,
  })
  const noValue = f.warranty_unit === 'none' || f.warranty_unit === 'lifetime'
  const days = f.license_days.trim() ? Number(f.license_days) : null
  const licenseOk = !isLicense || (!!f.license_plan && (days === null || (Number.isInteger(days) && days >= 1 && days <= 3650)))
  const valid = f.name.trim() && f.price >= 0 && f.min_qty >= 1 && f.max_qty >= f.min_qty && licenseOk
  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    if (!valid) return
    const { license_days: _d, license_plan, ...rest } = f
    save.mutate({
      ...rest,
      name: f.name.trim(),
      warranty_value: noValue ? 0 : f.warranty_value,
      ...(isLicense ? { license_plan, license_days: days } : {}),
    })
  }

  return (
    <Panel
      open
      wide
      onClose={onClose}
      title={product ? t('shop.catalog.editProduct') : t('shop.catalog.newProduct')}
      footer={
        <>
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
          <Button onClick={() => submit()} disabled={save.isPending || !valid}>
            {product ? t('shop.common.save') : t('shop.common.add')}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field label={t('shop.catalog.productName')} className="sm:col-span-2 lg:col-span-3">
          <Input required maxLength={256} value={f.name} onChange={(e) => set('name', e.target.value)} />
        </Field>
        <Field label={t('shop.catalog.categories')}>
          <Select value={f.category_id == null ? NONE : String(f.category_id)} onValueChange={(v) => set('category_id', v === NONE ? null : Number(v))}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NONE}>— {t('shop.catalog.uncategorized')} —</SelectItem>
              {categories.map((c) => (
                <SelectItem key={c.id} value={String(c.id)}>
                  {c.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label={t('shop.catalog.price')} hint={money(f.price)}>
          <Input type="number" min={0} step={100} required value={f.price} onChange={(e) => set('price', Number(e.target.value))} />
        </Field>
        <Field label={t('shop.catalog.deliveryType')}>
          <Select value={f.delivery_type} onValueChange={(v) => set('delivery_type', v as DeliveryType)}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {DELIVERY.map((d) => (
                <SelectItem key={d} value={d}>
                  {t(`shop.catalog.delivery.${d}`)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        {isLicense && (
          <>
            <Field label={t('shop.catalog.licensePlan')}>
              <Select value={f.license_plan ?? ''} onValueChange={(v) => set('license_plan', v)}>
                <SelectTrigger className="w-full" aria-invalid={!f.license_plan}>
                  <SelectValue placeholder="—" />
                </SelectTrigger>
                <SelectContent>
                  {plans.map((p) => (
                    <SelectItem key={p.id} value={p.id}>
                      {p.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label={t('shop.catalog.licenseDays')} hint={t('shop.catalog.licenseDaysHint')} className="sm:col-span-1 lg:col-span-2">
              <Input
                type="number"
                min={1}
                max={3650}
                placeholder={t('shop.catalog.lifetime')}
                value={f.license_days}
                aria-invalid={!licenseOk}
                onChange={(e) => set('license_days', e.target.value)}
              />
            </Field>
            <p className="text-xs text-muted-foreground sm:col-span-2 lg:col-span-3">{t('shop.catalog.licenseHint')}</p>
          </>
        )}
        <Field label={t('shop.catalog.minQty')}>
          <Input type="number" min={1} value={f.min_qty} onChange={(e) => set('min_qty', Number(e.target.value))} />
        </Field>
        <Field label={t('shop.catalog.maxQty')}>
          <Input type="number" min={1} value={f.max_qty} onChange={(e) => set('max_qty', Number(e.target.value))} aria-invalid={f.max_qty < f.min_qty} />
        </Field>
        <Field label={t('shop.catalog.sortOrder')}>
          <Input type="number" value={f.sort_order} onChange={(e) => set('sort_order', Number(e.target.value))} />
        </Field>
        <Field label={t('shop.catalog.description')} className="sm:col-span-2 lg:col-span-3">
          <Textarea maxLength={4000} className="min-h-28" value={f.description} onChange={(e) => set('description', e.target.value)} />
        </Field>
        <Field label={t('shop.catalog.warranty')}>
          <div className="flex gap-2">
            {!noValue && (
              <Input type="number" min={1} className="w-20" aria-label={t('shop.catalog.warrantyValue')} value={f.warranty_value} onChange={(e) => set('warranty_value', Number(e.target.value))} />
            )}
            <Select value={f.warranty_unit} onValueChange={(v) => set('warranty_unit', v as WarrantyUnit)}>
              <SelectTrigger className="min-w-0 flex-1">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {UNITS.map((u) => (
                  <SelectItem key={u} value={u}>
                    {t(`shop.catalog.units.${u}`)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </Field>
        <IconFields icon={f.icon} style={f.button_style} onIcon={(v) => set('icon', v)} onStyle={(v) => set('button_style', v)} />
        <div className="divide-y rounded-xl border px-4 sm:col-span-2 lg:col-span-3">
          <SettingRow title={t('shop.catalog.onSale')} hint={t('shop.catalog.onSaleHint')} control={<Switch checked={f.is_active} onCheckedChange={(v) => set('is_active', v)} />} />
          <SettingRow title={t('shop.catalog.pin')} hint={t('shop.catalog.pinHint')} control={<Switch checked={f.is_pinned} onCheckedChange={(v) => set('is_pinned', v)} />} />
          <SettingRow title={t('shop.catalog.oncePerUser')} control={<Switch checked={f.once_per_user} onCheckedChange={(v) => set('once_per_user', v)} />} />
        </div>
        <button type="submit" hidden />
      </form>
    </Panel>
  )
}

const TG_STYLE: Record<string, string> = {
  primary: 'bg-sky-500/20 text-sky-700 dark:text-sky-300',
  success: 'bg-emerald-500/20 text-emerald-700 dark:text-emerald-300',
  danger: 'bg-red-500/20 text-red-700 dark:text-red-300',
}

export function LayoutForm({ categories, products, onClose }: { categories: Category[]; products: Product[]; onClose: () => void }) {
  const { t } = useTranslation()
  const { data } = useQuery({ queryKey: shopKeys.layout, queryFn: shopApi.layout })
  const [draft, setDraft] = useState<ShopLayout | null>(null)
  const f = draft ?? data
  const save = useShopMutation(shopApi.saveLayout, { invalidate: [shopKeys.layout], success: t('shop.common.saved'), onSuccess: onClose })
  const set = (patch: Partial<ShopLayout>) => f && setDraft({ ...f, ...patch })

  const cats = categories.filter((c) => c.is_active)
  const prods = products.filter((p) => p.is_active && (p.is_pinned || p.category_id == null))
  const btn = (key: string, label: string, style: ButtonStyle) => (
    <span key={key} className={cn('truncate rounded-md bg-muted px-2 py-1.5 text-center text-xs', style && TG_STYLE[style])}>
      {label}
    </span>
  )
  const catGrid = f && (
    <div key="c" className="grid gap-1" style={{ gridTemplateColumns: `repeat(${f.category_columns}, minmax(0, 1fr))` }}>
      {cats.map((c) => btn(`c${c.id}`, iconLabel(c.icon || '📂') + c.name, c.button_style))}
    </div>
  )
  const prodList = f && (
    <div key="p" className="grid gap-1">
      {prods.map((p) => btn(`p${p.id}`, `${iconLabel(p.icon)}${p.name} | ${money(p.price)}${f.show_stock ? ` | 📦 ${p.delivery_type === 'stock' ? p.stock : '∞'}` : ''}`, p.button_style))}
    </div>
  )

  return (
    <Panel
      open
      onClose={onClose}
      title={t('shop.catalog.botMenu')}
      description={t('shop.catalog.layoutHint')}
      footer={
        <>
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
          <Button onClick={() => f && save.mutate(f)} disabled={!f || save.isPending}>
            {t('shop.common.save')}
          </Button>
        </>
      }
    >
      {!f ? (
        <Skeleton className="h-40 w-full rounded-xl" />
      ) : (
        <div className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('shop.catalog.columns')}>
              <Select value={String(f.category_columns)} onValueChange={(v) => set({ category_columns: Number(v) })}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {[1, 2, 3, 4].map((n) => (
                    <SelectItem key={n} value={String(n)}>
                      {t('shop.catalog.columnsN', { count: n })}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label={t('shop.catalog.layoutOrder')}>
              <Select value={f.order} onValueChange={(v) => set({ order: v as ShopLayout['order'] })}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="categories_first">{t('shop.catalog.categoriesFirst')}</SelectItem>
                  <SelectItem value="products_first">{t('shop.catalog.productsFirst')}</SelectItem>
                </SelectContent>
              </Select>
            </Field>
          </div>
          <div className="rounded-xl border px-4">
            <SettingRow title={t('shop.catalog.showStock')} control={<Switch checked={f.show_stock} onCheckedChange={(v) => set({ show_stock: v })} />} />
          </div>
          <div>
            <div className="mb-2 text-sm font-medium">{t('shop.catalog.preview')}</div>
            <div className="grid gap-1 rounded-xl border bg-muted/30 p-3">{f.order === 'products_first' ? [prodList, catGrid] : [catGrid, prodList]}</div>
          </div>
        </div>
      )}
    </Panel>
  )
}
