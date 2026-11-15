import { lazy } from 'react'
import { ChartColumn } from 'lucide-react'
import { defineShopScreen } from '@/modules/shop'

export default defineShopScreen({
  id: 'shopReports',
  path: '/shop/reports',
  page: lazy(() => import('./page')),
  permission: 'shop.view',
  icon: ChartColumn,
  order: 55,
  i18n: {
    vi: { title: 'Báo cáo', subtitle: 'Doanh thu, tiền nạp và khách mới theo khoảng thời gian' },
    en: { title: 'Reports', subtitle: 'Revenue, top-ups and new customers over a period' },
    zh: { title: '报表', subtitle: '按时间段统计收入、充值和新客户' },
  },
})
