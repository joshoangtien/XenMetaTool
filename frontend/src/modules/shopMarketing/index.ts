import { lazy } from 'react'
import { Megaphone } from 'lucide-react'
import { defineShopScreen } from '@/modules/shop'

export default defineShopScreen({
  id: 'shopMarketing',
  path: '/shop/marketing',
  page: lazy(() => import('./page')),
  permission: 'shop.marketing',
  icon: Megaphone,
  order: 50,
  i18n: {
    vi: { title: 'Marketing', subtitle: 'Sự kiện, mini game, điểm danh, giới thiệu, mã giảm giá và thông báo' },
    en: { title: 'Marketing', subtitle: 'Events, mini game, check-in, referrals, coupons and broadcasts' },
    zh: { title: '营销', subtitle: '活动、小游戏、签到、推荐、优惠码和群发通知' },
  },
})
