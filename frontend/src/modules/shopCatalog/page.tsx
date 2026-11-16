import { useMemo, useState } from 'react'
import { motion } from 'motion/react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { LayoutGrid, Package, Pencil, Pin, Plus, Search } from 'lucide-react'
import { cn } from '@/shared/lib/utils'
import { EmptyState, item, PageHeader } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { money, num, SectionCard, shopApi, shopKeys, ToneBadge, type Category, type Product } from '@/modules/shop'
import { CategoryForm, LayoutForm, ProductForm } from './forms'
import { iconLabel, licenseLabel } from './lib'
import { ProductPanel } from './product-panel'

type Filter = 'all' | 'pinned' | 'none' | number
type Dialog = { kind: 'category'; category: Category | null } | { kind: 'product-form'; product: Product | null } | { kind: 'product'; id: number } | { kind: 'layout' } | null

function StockMeter({ p, max }: { p: Product; max: number }) {
  const { t } = useTranslation()
  if (p.delivery_type === 'digital')
    return (
      <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>∞ · {t('shop.catalog.soldOnly', { sold: num(p.sold) })}</span>
        <ToneBadge tone="info">{p.file_name ? t('shop.catalog.digitalFile') : t('shop.catalog.digitalBadge')}</ToneBadge>
      </div>
    )
  if (p.delivery_type === 'license')
    return (
      <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>∞ · {t('shop.catalog.soldOnly', { sold: num(p.sold) })}</span>
        <ToneBadge tone="primary">{licenseLabel(t, p)}</ToneBadge>
      </div>
    )
  if (p.delivery_type === 'manual')
    return (
      <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>{t('shop.catalog.soldOnly', { sold: num(p.sold) })}</span>
        <ToneBadge tone="muted">{t('shop.catalog.manualBadge')}</ToneBadge>
      </div>
    )
  return (
    <div className="grid gap-2">
      <div className="h-1.5 overflow-hidden rounded-full bg-muted" title={t('shop.catalog.left', { stock: p.stock, sold: p.sold })}>
        <div className="h-full rounded-full bg-primary" style={{ width: `${(p.stock / max) * 100}%` }} />
      </div>
      <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
        <span className="tabular-nums">{t('shop.catalog.left', { stock: num(p.stock), sold: num(p.sold) })}</span>
        {p.stock === 0 ? (
          <ToneBadge tone="destructive">{t('shop.catalog.soldOut')}</ToneBadge>
        ) : p.stock <= 5 ? (
          <ToneBadge tone="warning">{t('shop.catalog.lowStock')}</ToneBadge>
        ) : (
          <ToneBadge tone="success">{t('shop.catalog.inStock')}</ToneBadge>
        )}
      </div>
    </div>
  )
}

export default function ShopCatalog() {
  const { t } = useTranslation()
  const [filter, setFilter] = useState<Filter>('all')
  const [q, setQ] = useState('')
  const [dialog, setDialog] = useState<Dialog>(null)
  const { data: categories = [], isPending: catsLoading } = useQuery({ queryKey: shopKeys.categories, queryFn: shopApi.categories })
  const { data: products = [], isPending: prodsLoading } = useQuery({ queryKey: shopKeys.products, queryFn: shopApi.products })

  const visible = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return products.filter(
      (p) =>
        (filter === 'all' || (filter === 'pinned' && p.is_pinned) || (filter === 'none' && p.category_id == null) || p.category_id === filter) &&
        (!needle || p.name.toLowerCase().includes(needle)),
    )
  }, [products, filter, q])
  const maxStock = Math.max(1, ...visible.map((p) => p.stock + p.sold))
  const open = dialog?.kind === 'product' ? products.find((p) => p.id === dialog.id) : undefined

  const filters: { key: Filter; label: string; count: number; icon?: React.ReactNode }[] = [
    { key: 'all', label: t('shop.catalog.all'), count: products.length },
    { key: 'pinned', label: t('shop.catalog.pinned'), count: products.filter((p) => p.is_pinned).length, icon: <Pin className="size-3.5" /> },
    { key: 'none', label: t('shop.catalog.uncategorized'), count: products.filter((p) => p.category_id == null).length },
  ]
  const filterBtn = (active: boolean, extra?: string) =>
    cn('flex min-w-0 flex-1 items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-sm transition-colors', active ? 'bg-primary/10 font-medium text-primary' : 'hover:bg-muted', extra)

  return (
    <>
      <PageHeader
        title={t('shopCatalog.title')}
        description={t('shopCatalog.subtitle')}
        actions={
          <>
            <Button variant="outline" onClick={() => setDialog({ kind: 'layout' })}>
              <LayoutGrid /> {t('shop.catalog.botMenu')}
            </Button>
            <Button variant="outline" onClick={() => setDialog({ kind: 'category', category: null })}>
              <Plus /> {t('shop.catalog.addCategory')}
            </Button>
            <Button onClick={() => setDialog({ kind: 'product-form', product: null })} className="rounded-xl shadow-md shadow-primary/25">
              <Plus /> {t('shop.catalog.addProduct')}
            </Button>
          </>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
        <SectionCard title={t('shop.catalog.categories')} className="self-start lg:sticky lg:top-20" bodyClassName="p-2">
          <div className="grid gap-0.5">
            {filters.map((f) => (
              <button key={String(f.key)} className={filterBtn(filter === f.key)} onClick={() => setFilter(f.key)}>
                <span className="flex min-w-0 items-center gap-1.5 truncate">
                  {f.icon}
                  {f.label}
                </span>
                <span className="text-xs text-muted-foreground tabular-nums">{f.count}</span>
              </button>
            ))}
            <div className="my-1.5 border-t border-dashed" />
            {catsLoading ? (
              <Skeleton className="h-24 w-full rounded-lg" />
            ) : categories.length === 0 ? (
              <p className="px-3 py-2 text-xs text-muted-foreground">{t('shop.catalog.noCategories')}</p>
            ) : (
              categories.map((c) => (
                <div key={c.id} className="group flex items-center gap-1">
                  <button className={filterBtn(filter === c.id, !c.is_active ? 'opacity-60' : undefined)} onClick={() => setFilter(c.id)}>
                    <span className="min-w-0 truncate">
                      {iconLabel(c.icon)}
                      {c.name}
                    </span>
                    <span className="text-xs text-muted-foreground tabular-nums">{c.products}</span>
                  </button>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-8 shrink-0 text-muted-foreground"
                    aria-label={`${t('shop.common.edit')} ${c.name}`}
                    onClick={() => setDialog({ kind: 'category', category: c })}
                  >
                    <Pencil className="size-3.5" />
                  </Button>
                </div>
              ))
            )}
          </div>
        </SectionCard>

        <div className="min-w-0">
          <div className="relative mb-4">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input className="pl-9" placeholder={t('shop.catalog.searchProducts')} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          {prodsLoading ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-40 rounded-2xl" />
              ))}
            </div>
          ) : visible.length === 0 ? (
            <Card className="rounded-2xl shadow-soft">
              <EmptyState icon={Package} title={t('shop.catalog.noProducts')} hint={t('shop.catalog.noProductsHint')} />
            </Card>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {visible.map((p) => (
                <motion.button
                  key={p.id}
                  variants={item}
                  initial="hidden"
                  animate="show"
                  whileHover={{ y: -2 }}
                  onClick={() => setDialog({ kind: 'product', id: p.id })}
                  className={cn('flex flex-col gap-3 rounded-2xl border bg-card p-4 text-left shadow-soft transition-colors hover:border-primary/40', !p.is_active && 'opacity-70')}
                >
                  <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span className="min-w-0 truncate">{p.category ?? t('shop.catalog.uncategorized')}</span>
                    <span className="flex shrink-0 gap-1">
                      {p.is_pinned && (
                        <ToneBadge tone="primary">
                          <Pin className="size-3" /> {t('shop.catalog.pinned')}
                        </ToneBadge>
                      )}
                      {!p.is_active && <ToneBadge tone="muted">{t('shop.common.hidden')}</ToneBadge>}
                    </span>
                  </div>
                  <div>
                    <div className="line-clamp-2 font-medium">
                      {iconLabel(p.icon)}
                      {p.name}
                    </div>
                    {p.warranty_unit !== 'none' && <div className="mt-0.5 text-xs text-muted-foreground">{t('shop.catalog.warrantyShort', { label: p.warranty_label })}</div>}
                  </div>
                  <div className="text-lg font-semibold tabular-nums">{money(p.price)}</div>
                  <div className="mt-auto">
                    <StockMeter p={p} max={maxStock} />
                  </div>
                </motion.button>
              ))}
            </div>
          )}
        </div>
      </div>

      {dialog?.kind === 'category' && (
        <CategoryForm category={dialog.category} onClose={() => setDialog(null)} onDeleted={(id) => filter === id && setFilter('all')} />
      )}
      {dialog?.kind === 'product-form' && (
        <ProductForm
          product={dialog.product}
          categories={categories}
          defaults={{ category_id: typeof filter === 'number' ? filter : null, is_pinned: filter === 'pinned' }}
          onClose={() => setDialog(dialog.product ? { kind: 'product', id: dialog.product.id } : null)}
          onSaved={(p) => setDialog({ kind: 'product', id: p.id })}
        />
      )}
      {open && <ProductPanel key={open.id} product={open} onClose={() => setDialog(null)} onEdit={() => setDialog({ kind: 'product-form', product: open })} />}
      {dialog?.kind === 'layout' && <LayoutForm categories={categories} products={products} onClose={() => setDialog(null)} />}
    </>
  )
}
