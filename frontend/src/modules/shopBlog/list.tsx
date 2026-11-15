import { useState } from 'react'
import { motion } from 'motion/react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { Eye, FileText, Lock, NotebookPen, Plus } from 'lucide-react'
import { relativeTime } from '@/shared/lib/format'
import { EmptyState, item, PageHeader } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { FilterTabs, num, shopApi, shopKeys, StatCard, useShopMutation } from '@/modules/shop'
import { PostBadges } from './badges'

type Filter = 'all' | 'public' | 'private'

export function PostList() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [filter, setFilter] = useState<Filter>('all')
  const { data: posts, isPending } = useQuery({ queryKey: shopKeys.posts, queryFn: shopApi.posts })
  const create = useShopMutation(() => shopApi.createPost(''), { invalidate: [shopKeys.posts], onSuccess: (p) => navigate(`/shop/blog?id=${p.id}`) })
  const all = posts ?? []
  const pub = all.filter((p) => p.is_public).length
  const shown = all.filter((p) => (filter === 'all' ? true : filter === 'public' ? p.is_public : !p.is_public))

  return (
    <>
      <PageHeader
        title={t('shopBlog.title')}
        description={t('shopBlog.subtitle')}
        actions={
          <>
            <Button variant="outline" asChild>
              <a href="/blog" target="_blank" rel="noopener noreferrer">
                {t('shop.blog.openBlog')}
              </a>
            </Button>
            <Button onClick={() => create.mutate(undefined)} disabled={create.isPending} className="rounded-xl shadow-md shadow-primary/25">
              <Plus /> {t('shop.blog.newPost')}
            </Button>
          </>
        }
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard loading={isPending} label={t('shop.blog.posts')} value={num(all.length)} hint={t('shop.blog.postsHint', { public: num(pub), private: num(all.length - pub) })} icon={NotebookPen} />
        <StatCard loading={isPending} label={t('shop.blog.views')} value={num(all.reduce((s, p) => s + p.views, 0))} icon={Eye} tone="bg-info" />
        <StatCard loading={isPending} label={t('shop.blog.withPassword')} value={num(all.filter((p) => p.has_password).length)} icon={Lock} tone="bg-warning" />
      </div>

      <div className="mt-6 mb-4">
        <FilterTabs<Filter>
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'all', label: t('shop.common.all') },
            { value: 'public', label: t('shop.blog.filterPublic') },
            { value: 'private', label: t('shop.blog.filterPrivate') },
          ]}
        />
      </div>

      {isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-72 rounded-2xl" />
          ))}
        </div>
      ) : shown.length === 0 ? (
        <Card className="rounded-2xl shadow-soft">
          <EmptyState icon={FileText} title={all.length ? t('shop.blog.emptyFilter') : t('shop.blog.empty')} hint={all.length ? undefined : t('shop.blog.emptyHint')} />
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {shown.map((p) => (
            <motion.button
              key={p.id}
              variants={item}
              initial="hidden"
              animate="show"
              whileHover={{ y: -2 }}
              onClick={() => navigate(`/shop/blog?id=${p.id}`)}
              className="flex flex-col overflow-hidden rounded-2xl border bg-card text-left shadow-soft transition-colors hover:border-primary/40"
            >
              <div className="grid aspect-[2/1] place-items-center overflow-hidden bg-gradient-to-br from-primary/80 to-info/70 text-4xl font-semibold text-white">
                {p.thumb ? <img src={p.thumb} alt="" loading="lazy" className="size-full object-cover" /> : (p.title || '?').trim().charAt(0).toUpperCase() || '?'}
              </div>
              <div className="flex flex-1 flex-col gap-2 p-4">
                <PostBadges post={p} />
                <div className="line-clamp-2 font-medium">{p.title || t('shop.blog.untitled')}</div>
                <p className="line-clamp-2 text-sm text-muted-foreground">{p.excerpt || t('shop.blog.noContent')}</p>
                <div className="mt-auto flex flex-wrap gap-x-3 pt-1 text-xs text-muted-foreground">
                  <span>{relativeTime(p.updated_at, i18n.language) ?? '—'}</span>
                  <span>{t('shop.blog.words', { count: num(p.word_count) })}</span>
                  {p.is_public && (
                    <span className="flex items-center gap-1">
                      <Eye className="size-3" /> {num(p.views)}
                    </span>
                  )}
                </div>
              </div>
            </motion.button>
          ))}
        </div>
      )}
    </>
  )
}
