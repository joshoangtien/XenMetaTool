import { lazy } from 'react'
import { LayoutDashboard } from 'lucide-react'
import { defineModule } from '@/core/module'
import i18n from './i18n'

/** Shop Telegram (gộp từ bot). Module này là màn Tổng quan và là API công khai cho các màn shop khác. */
export default defineModule({
  id: 'shop',
  path: '/shop',
  page: lazy(() => import('./page')),
  permission: 'shop.view',
  nav: { group: 'shop', icon: LayoutDashboard, order: 10 },
  i18n,
  backend: 'shop',
})

export type { ShopMessages } from './i18n'
export * from './api'
export * from './lib'
export * from './components'
export { OrderStatusBadge, ClaimStatusBadge, PaymentStatusBadge, InvoiceStatusBadge } from './status'
export { defineShopScreen, type ShopScreenMessages } from './screen'
export { useShopMutation, useConfirm, usePrompt, useDebounced, shopKeys, type PromptField } from './hooks'
export { TelegramLinkPanel } from './link-card'
