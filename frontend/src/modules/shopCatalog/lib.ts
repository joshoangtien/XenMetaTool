import type { TFunction } from 'i18next'
import { isCustomEmoji, type Product } from '@/modules/shop'

/** Nhãn icon nút Telegram: emoji hiện thẳng, custom emoji (ID số) hiện dấu ◆. */
export const iconLabel = (icon: string | null | undefined) => (!icon ? '' : isCustomEmoji(icon) ? '◆ ' : `${icon} `)

/** "Pro · 30 ngày" / "Business · trọn đời" */
export const licenseLabel = (t: TFunction, p: Pick<Product, 'license_plan' | 'license_days'>) =>
  t('shop.catalog.licenseLabel', {
    plan: (p.license_plan ?? '?').replace(/^./, (c) => c.toUpperCase()),
    days: p.license_days == null ? t('shop.catalog.lifetime') : t('shop.catalog.daysN', { count: p.license_days }),
  })
