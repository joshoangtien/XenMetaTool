import { lazy } from 'react'
import { Wallet } from 'lucide-react'
import { defineShopScreen } from '@/modules/shop'

export default defineShopScreen({
  id: 'shopMoney',
  path: '/shop/money',
  page: lazy(() => import('./page')),
  permission: 'shop.money',
  icon: Wallet,
  order: 45,
  i18n: {
    vi: { title: 'Tiền', subtitle: 'Nạp tiền, đối soát giao dịch, sổ cái ví và Binance Pay' },
    en: { title: 'Money', subtitle: 'Top-ups, reconciliation, wallet ledger and Binance Pay' },
    zh: { title: '资金', subtitle: '充值、对账、钱包流水和 Binance Pay' },
  },
})
