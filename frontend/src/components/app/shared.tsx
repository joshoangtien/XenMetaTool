import { useEffect, type ReactNode } from 'react'
import { animate, motion, useMotionValue, useTransform, type Variants } from 'motion/react'
import { useTranslation } from 'react-i18next'
import type { LucideIcon } from 'lucide-react'
import type { TaskStatus } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'

/** Stagger children in on mount — use with <motion.div variants={item}>. */
export const stagger: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.05 } } }
export const item: Variants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { type: 'spring', stiffness: 380, damping: 32 } },
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <motion.div variants={item} className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-balance">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </motion.div>
  )
}

export function AnimatedNumber({ value, className }: { value: number; className?: string }) {
  const mv = useMotionValue(0)
  const rounded = useTransform(mv, (v) => Math.round(v).toLocaleString())
  useEffect(() => {
    const c = animate(mv, value, { duration: 0.8, ease: [0.16, 1, 0.3, 1] })
    return () => c.stop()
  }, [mv, value])
  return <motion.span className={cn('tabular-nums', className)}>{rounded}</motion.span>
}

const statusStyle: Record<TaskStatus, string> = {
  pending: 'border-border bg-muted text-muted-foreground',
  running: 'border-info/25 bg-info/10 text-info',
  done: 'border-success/25 bg-success/10 text-success',
  failed: 'border-destructive/25 bg-destructive/10 text-destructive',
  stopped: 'border-warning/25 bg-warning/10 text-warning',
}

export function StatusBadge({ status }: { status: TaskStatus }) {
  const { t } = useTranslation()
  return (
    <Badge variant="outline" className={cn('gap-1.5', statusStyle[status])}>
      <span className={cn('size-1.5 rounded-full bg-current', status === 'running' && 'animate-pulse')} />
      {t(`status.${status}`)}
    </Badge>
  )
}

export function EmptyState({ icon: Icon, title, hint, action }: { icon: LucideIcon; title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-12 text-center">
      <div className="relative grid size-12 place-items-center rounded-2xl border bg-muted/50">
        <div className="absolute inset-0 rounded-2xl bg-primary/10 blur-xl" />
        <Icon className="relative size-5 text-muted-foreground" />
      </div>
      <div>
        <div className="text-sm font-medium">{title}</div>
        {hint && <div className="mt-0.5 text-xs text-muted-foreground">{hint}</div>}
      </div>
      {action}
    </div>
  )
}

export function LangCode({ code }: { code: string }) {
  return (
    <span className="inline-grid h-4 min-w-6 place-items-center rounded bg-muted px-1 text-[10px] font-semibold text-muted-foreground uppercase">
      {code}
    </span>
  )
}

export function ProgressBar({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cn('h-1.5 overflow-hidden rounded-full bg-muted', className)}>
      <motion.div
        className="h-full rounded-full bg-linear-to-r from-primary to-fuchsia-500"
        initial={false}
        animate={{ width: `${value}%` }}
        transition={{ type: 'spring', stiffness: 120, damping: 20 }}
      />
    </div>
  )
}
