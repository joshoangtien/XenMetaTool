import type { ComponentType, LazyExoticComponent } from 'react'
import type { LucideIcon } from 'lucide-react'
import { defineModule } from '@/core/module'

export type ShopScreenMessages = { title: string; subtitle: string }
type Titles = ShopScreenMessages

/**
 * Một màn hình shop = 1 module (route + mục menu nhóm "Shop"). Chuỗi chi tiết nằm ở module `shop`;
 * ở đây chỉ dịch tiêu đề, đủ để menu/command palette hiện đúng ngôn ngữ.
 */
export function defineShopScreen<const Id extends string>(m: {
  id: Id
  path: `/shop/${string}`
  page: LazyExoticComponent<ComponentType>
  permission: string
  icon: LucideIcon
  order: number
  i18n: { vi: Titles; en: Titles; zh: Titles }
}) {
  return defineModule<Id, Titles>({
    id: m.id,
    path: m.path,
    page: m.page,
    permission: m.permission,
    nav: { group: 'shop', icon: m.icon, order: m.order },
    i18n: m.i18n,
    backend: 'shop',
  })
}
