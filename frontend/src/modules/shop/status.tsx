import { useTranslation } from 'react-i18next'
import type { OrderStatus } from './api'
import { ToneBadge } from './components'
import { ORDER_TONE } from './lib'

export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  const { t } = useTranslation()
  return <ToneBadge tone={ORDER_TONE[status] ?? 'muted'}>{t(`shop.orderStatus.${status}`)}</ToneBadge>
}
