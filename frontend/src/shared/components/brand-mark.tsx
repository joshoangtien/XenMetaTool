import { Hexagon } from 'lucide-react'
import { cn } from '@/shared/lib/utils'

/** Logo kiểu "Shop Control": ô vuông xanh chanh viền đen, xoay nhẹ, bóng đổ đặc. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        'grid size-9 shrink-0 -rotate-6 place-items-center rounded-lg border-2 border-black bg-primary text-primary-foreground shadow-[3px_3px_0_0_#000] transition-transform duration-300 hover:rotate-6',
        className,
      )}
    >
      <Hexagon className="size-[18px]" strokeWidth={2.5} />
    </span>
  )
}
