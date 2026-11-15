import { lazy } from 'react'
import { NotebookPen } from 'lucide-react'
import { defineShopScreen } from '@/modules/shop'

export default defineShopScreen({
  id: 'shopBlog',
  path: '/shop/blog',
  page: lazy(() => import('./page')),
  permission: 'shop.blog',
  icon: NotebookPen,
  order: 60,
  i18n: {
    vi: { title: 'Blog', subtitle: 'Viết bài kiểu Notion, chia sẻ công khai/riêng tư, đặt mật khẩu' },
    en: { title: 'Blog', subtitle: 'Notion-style posts, public/private sharing, passwords' },
    zh: { title: '博客', subtitle: '类 Notion 写作，公开/私密分享，可设密码' },
  },
})
