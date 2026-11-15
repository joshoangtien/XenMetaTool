import { lazy } from 'react'
import { ShoppingCart } from 'lucide-react'
import { defineShopScreen } from '@/modules/shop'

export default defineShopScreen({
  id: 'shopOrders',
  path: '/shop/orders',
  page: lazy(() => import('./page')),
  permission: 'shop.orders',
  icon: ShoppingCart,
  order: 30,
  i18n: {
    vi: { title: 'Đơn hàng', subtitle: 'Giao đơn chờ xử lý, hủy và tra cứu đơn' },
    en: { title: 'Orders', subtitle: 'Deliver pending orders, cancel and look up orders' },
    zh: { title: '订单', subtitle: '交付待处理订单、取消和查询订单' },
  },
})
