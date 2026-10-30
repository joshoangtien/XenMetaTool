import { Crown, Gem } from 'lucide-react'
import { Badge } from '@/shared/components/ui/badge'
import { cn } from '@/shared/lib/utils'

const STYLE: Record<string, string> = {
  free: 'border-border bg-muted text-muted-foreground',
  pro: 'border-0 bg-linear-to-r from-violet-500 to-fuchsia-500 text-white shadow-sm shadow-fuchsia-500/30',
  business: 'border-0 bg-linear-to-r from-amber-400 to-orange-500 text-white shadow-sm shadow-amber-500/30',
}

export function PlanBadge({ plan, label, className }: { plan: string; label: string; className?: string }) {
  return (
    <Badge variant="outline" className={cn('gap-1 font-mono text-[10px] tracking-wide uppercase', STYLE[plan] ?? STYLE.free, className)}>
      {plan === 'business' ? <Crown /> : plan === 'pro' ? <Gem /> : null}
      {label}
    </Badge>
  )
}
