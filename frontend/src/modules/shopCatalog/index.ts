import { lazy } from 'react'
import { Package } from 'lucide-react'
import { defineShopScreen } from '@/modules/shop'

export default defineShopScreen({
  id: 'shopCatalog',
  path: '/shop/catalog',
  page: lazy(() => import('./page')),
  permission: 'shop.catalog',
  icon: Package,
  order: 20,
  i18n: {
    vi: { title: 'Kho hàng', subtitle: 'Danh mục, sản phẩm và nhập hàng cho bot' },
    en: { title: 'Inventory', subtitle: 'Categories, products and stock for the bot' },
    zh: { title: '库存', subtitle: '机器人的分类、商品和进货' },
  },
})
