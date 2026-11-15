import { useTranslation } from 'react-i18next'
import type { BinanceInvoice, ClaimStatus, OrderStatus, Payment } from './api'
import { ToneBadge } from './components'
import { CLAIM_TONE, ORDER_TONE, PAYMENT_TONE, type Tone } from './lib'

export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  const { t } = useTranslation()
  return <ToneBadge tone={ORDER_TONE[status] ?? 'muted'}>{t(`shop.orderStatus.${status}`)}</ToneBadge>
}

export function ClaimStatusBadge({ status }: { status: ClaimStatus }) {
  const { t } = useTranslation()
  return <ToneBadge tone={CLAIM_TONE[status] ?? 'muted'}>{t(`shop.claimStatus.${status}`)}</ToneBadge>
}

export function PaymentStatusBadge({ status }: { status: Payment['status'] }) {
  const { t } = useTranslation()
  return <ToneBadge tone={PAYMENT_TONE[status] ?? 'muted'}>{t(`shop.paymentStatus.${status}`)}</ToneBadge>
}

const INVOICE_TONE: Record<BinanceInvoice['status'], Tone> = { pending: 'warning', paid: 'success', cancelled: 'muted' }
export function InvoiceStatusBadge({ status }: { status: BinanceInvoice['status'] }) {
  const { t } = useTranslation()
  return <ToneBadge tone={INVOICE_TONE[status]}>{t(`shop.invoiceStatus.${status}`)}</ToneBadge>
}
