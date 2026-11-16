import { Link } from 'react-router'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { Activity, ArrowUpRight, CheckCircle2, Inbox, Layers, Plus, XCircle, type LucideIcon } from 'lucide-react'
import { useCan } from '@/core/auth'
import { cn } from '@/shared/lib/utils'
import { dateTime } from '@/shared/lib/format'
import { StatusBadge, useCreateTask, useTasks, useTaskStats } from '@/modules/tasks'
import { Button } from '@/shared/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { AnimatedNumber, EmptyState, item, PageHeader, ProgressBar } from '@/shared/components'

const MotionCard = motion.create(Card)

function StatCard({ label, value, icon: Icon, tone, loading }: { label: string; value: number; icon: LucideIcon; tone: string; loading: boolean }) {
  return (
    <MotionCard
      variants={item}
      whileHover={{ y: -3 }}
      transition={{ type: 'spring', stiffness: 400, damping: 28 }}
      className="group relative gap-0 overflow-hidden rounded-2xl p-5 shadow-soft"
    >
      <div className={cn('absolute -top-10 -right-10 size-32 rounded-full opacity-0 blur-3xl transition-opacity duration-500 group-hover:opacity-30', tone)} />
      <div className="flex items-center justify-between">
        <span className="text-sm text-muted-foreground">{label}</span>
        <div
          className={cn(
            'grid size-9 place-items-center rounded-xl border-2 border-black shadow-[2px_2px_0_0_#000]',
            tone,
            tone === 'bg-primary' ? 'text-primary-foreground' : 'text-white',
          )}
        >
          <Icon className="size-4" />
        </div>
      </div>
      {loading ? (
        <Skeleton className="mt-4 h-9 w-14 rounded-lg" />
      ) : (
        <AnimatedNumber value={value} className="mt-4 block text-3xl font-semibold tracking-tight" />
      )}
    </MotionCard>
  )
}

function SuccessRing({ rate }: { rate: number }) {
  const r = 52
  const c = 2 * Math.PI * r
  return (
    <div className="relative mx-auto size-40">
      <svg viewBox="0 0 120 120" className="size-full -rotate-90">
        <defs>
          <linearGradient id="ring" x1="0" x2="1">
            <stop offset="0%" stopColor="var(--chart-1)" />
            <stop offset="100%" stopColor="var(--success)" />
          </linearGradient>
        </defs>
        <circle cx="60" cy="60" r={r} fill="none" stroke="var(--muted)" strokeWidth="10" />
        <motion.circle
          cx="60"
          cy="60"
          r={r}
          fill="none"
          stroke="url(#ring)"
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - rate / 100) }}
          transition={{ duration: 1, ease: [0.16, 1, 0.3, 1] }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center">
        <span className="text-3xl font-semibold tracking-tight">
          <AnimatedNumber value={rate} />%
        </span>
      </div>
    </div>
  )
}

export default function Dashboard() {
  const { t, i18n } = useTranslation()
  const { data: tasks = [], isPending: tasksLoading } = useTasks()
  const { data: stats, isPending: loading } = useTaskStats()
  const create = useCreateTask()
  const can = useCan()

  const count = (s: 'total' | 'running' | 'done' | 'failed') => stats?.[s] ?? 0
  const finished = count('done') + count('failed')
  const rate = finished ? Math.round((count('done') / finished) * 100) : 0

  return (
    <>
      <PageHeader
        title={t('dashboard.greeting')}
        description={t('dashboard.subtitle')}
        actions={
          can('tasks.run') && (
            <Button onClick={() => create.mutate()} disabled={create.isPending} className="rounded-xl shadow-md shadow-primary/25">
              <Plus /> {t('tasks.create')}
            </Button>
          )
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard loading={loading} label={t('dashboard.total')} value={count('total')} icon={Layers} tone="bg-primary" />
        <StatCard loading={loading} label={t('dashboard.running')} value={count('running')} icon={Activity} tone="bg-info" />
        <StatCard loading={loading} label={t('dashboard.done')} value={count('done')} icon={CheckCircle2} tone="bg-success" />
        <StatCard loading={loading} label={t('dashboard.failed')} value={count('failed')} icon={XCircle} tone="bg-destructive" />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <MotionCard variants={item} className="gap-0 overflow-hidden rounded-2xl py-0 shadow-soft lg:col-span-2">
          <CardHeader className="border-b py-4!">
            <CardTitle className="text-sm">{t('dashboard.recent')}</CardTitle>
            <CardAction>
              <Button variant="ghost" size="sm" asChild className="text-muted-foreground">
                <Link to="/tasks">
                  {t('dashboard.viewAll')} <ArrowUpRight />
                </Link>
              </Button>
            </CardAction>
          </CardHeader>
          <CardContent className="px-0">
            {tasksLoading ? (
              <div className="space-y-3 p-5">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-10 w-full rounded-lg" />
                ))}
              </div>
            ) : tasks.length === 0 ? (
              <EmptyState icon={Inbox} title={t('dashboard.empty')} hint={t('dashboard.emptyHint')} />
            ) : (
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="pl-5">{t('dashboard.colName')}</TableHead>
                    <TableHead>{t('dashboard.colStatus')}</TableHead>
                    <TableHead>{t('dashboard.colProgress')}</TableHead>
                    <TableHead className="pr-5 text-right">{t('dashboard.colCreated')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {tasks.slice(0, 6).map((task) => (
                    <TableRow key={task.id}>
                      <TableCell className="pl-5">
                        <div className="font-medium">{task.name}</div>
                        <div className="font-mono text-[11px] text-muted-foreground">{task.id}</div>
                      </TableCell>
                      <TableCell>
                        <StatusBadge status={task.status} />
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <ProgressBar value={task.progress} className="w-24" />
                          <span className="text-xs text-muted-foreground tabular-nums">{task.progress}%</span>
                        </div>
                      </TableCell>
                      <TableCell className="pr-5 text-right text-xs text-muted-foreground">
                        {dateTime(task.created_at, i18n.language)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </MotionCard>

        <MotionCard variants={item} className="rounded-2xl shadow-soft">
          <CardHeader>
            <CardTitle className="text-sm">{t('dashboard.successRate')}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            <SuccessRing rate={rate} />
            <div className="grid grid-cols-2 gap-3 text-center">
              <div className="rounded-xl border bg-muted/40 p-3">
                <div className="text-xs text-muted-foreground">{t('dashboard.success')}</div>
                <AnimatedNumber value={count('done')} className="mt-0.5 block text-lg font-semibold text-success" />
              </div>
              <div className="rounded-xl border bg-muted/40 p-3">
                <div className="text-xs text-muted-foreground">{t('dashboard.failure')}</div>
                <AnimatedNumber value={count('failed')} className="mt-0.5 block text-lg font-semibold text-destructive" />
              </div>
            </div>
          </CardContent>
        </MotionCard>
      </div>
    </>
  )
}
