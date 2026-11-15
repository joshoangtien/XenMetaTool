import { lazy } from 'react'
import { Contact } from 'lucide-react'
import { defineShopScreen } from '@/modules/shop'

export default defineShopScreen({
  id: 'shopCustomers',
  path: '/shop/customers',
  page: lazy(() => import('./page')),
  permission: 'shop.customers',
  icon: Contact,
  order: 40,
  i18n: {
    vi: { title: 'Khách hàng', subtitle: 'Số dư, khóa tài khoản và lịch sử của khách Telegram' },
    en: { title: 'Customers', subtitle: 'Balances, bans and history of Telegram customers' },
    zh: { title: '客户', subtitle: 'Telegram 客户的余额、封禁和记录' },
  },
})
