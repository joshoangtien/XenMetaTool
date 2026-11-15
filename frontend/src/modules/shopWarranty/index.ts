import { lazy } from 'react'
import { ShieldCheck } from 'lucide-react'
import { defineShopScreen } from '@/modules/shop'

export default defineShopScreen({
  id: 'shopWarranty',
  path: '/shop/warranty',
  page: lazy(() => import('./page')),
  permission: 'shop.orders',
  icon: ShieldCheck,
  order: 35,
  i18n: {
    vi: { title: 'Bảo hành', subtitle: 'Yêu cầu bảo hành từ khách: đổi hàng, hoàn tiền hoặc từ chối' },
    en: { title: 'Warranty', subtitle: 'Customer warranty claims: replace, refund or reject' },
    zh: { title: '售后', subtitle: '客户售后申请：换货、退款或拒绝' },
  },
})
