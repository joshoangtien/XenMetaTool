import { useTranslation } from 'react-i18next'
import { Globe, Link2, Lock } from 'lucide-react'
import { ToneBadge, type Post } from '@/modules/shop'

export function PostBadges({ post }: { post: Pick<Post, 'is_public' | 'has_password' | 'is_listed'> }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-wrap gap-1.5">
      {post.is_public ? (
        <ToneBadge tone="success">
          <Globe className="size-3" /> {t('shop.blog.public')}
        </ToneBadge>
      ) : (
        <ToneBadge tone="muted">{t('shop.blog.private')}</ToneBadge>
      )}
      {post.has_password && (
        <ToneBadge tone="warning">
          <Lock className="size-3" /> {t('shop.blog.password')}
        </ToneBadge>
      )}
      {post.is_public && !post.is_listed && (
        <ToneBadge tone="muted">
          <Link2 className="size-3" /> {t('shop.blog.linkOnly')}
        </ToneBadge>
      )}
    </div>
  )
}
