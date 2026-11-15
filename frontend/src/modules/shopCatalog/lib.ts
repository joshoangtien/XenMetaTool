import { isCustomEmoji } from '@/modules/shop'

/** Nhãn icon nút Telegram: emoji hiện thẳng, custom emoji (ID số) hiện dấu ◆. */
export const iconLabel = (icon: string | null | undefined) => (!icon ? '' : isCustomEmoji(icon) ? '◆ ' : `${icon} `)
