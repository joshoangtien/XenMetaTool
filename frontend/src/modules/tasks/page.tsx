import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { Inbox, ListTodo, Plus, RotateCcw, Square, Terminal } from 'lucide-react'
import { useCan } from '@/core/auth'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'
import { EmptyState, item, PageHeader, ProgressBar } from '@/shared/components'
import { StatusBadge } from './components/status-badge'
import { useCreateTask, useRetryTask, useStopTask, useTaskLogs, useTasks } from './hooks'
import { canRetry, isWaitingToRetry } from './lib'
import { ACTIVE_STATUSES, type Task } from './types'

const MotionCard = motion.create(Card)
type Filter = 'all' | 'running' | 'done'

const matches = (task: Task, f: Filter) => f === 'all' || (f === 'running') === ACTIVE_STATUSES.includes(task.status)

export default function Tasks() {
  const { t } = useTranslation()
  const { data: tasks = [], isPending: loading } = useTasks()
  const create = useCreateTask()
  const stop = useStopTask()
  const retry = useRetryTask()
  const [selected, setSelected] = useState<string | null>(null)
  const [filter, setFilter] = useState<Filter>('all')
  const logs = useTaskLogs(selected)
  const logRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: 'smooth' })
  }, [logs])

  const visible = tasks.filter((x) => matches(x, filter))
  const current = tasks.find((x) => x.id === selected)

  const can = useCan()
  const onCreate = () => create.mutate(undefined, { onSuccess: (task) => setSelected(task.id) })

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader
        title={t('tasks.title')}
        description={t('tasks.subtitle')}
        actions={
          can('tasks.run') && (
            <Button onClick={onCreate} disabled={create.isPending} className="rounded-xl shadow-md shadow-primary/25">
              <Plus /> {t('tasks.create')}
            </Button>
          )
        }
      />

      <div className="grid min-h-[520px] flex-1 grid-cols-1 gap-4 lg:grid-cols-5">
        {/* list */}
        <MotionCard variants={item} className="flex min-h-0 flex-col gap-0 overflow-hidden rounded-2xl py-0 shadow-soft lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
            <div className="flex items-center gap-2 text-sm font-semibold whitespace-nowrap">
              <ListTodo className="size-4 text-muted-foreground" />
              {t('tasks.list')}
              <span className="rounded-md bg-muted px-1.5 text-xs text-muted-foreground tabular-nums">{tasks.length}</span>
            </div>
            <Tabs value={filter} onValueChange={(v) => setFilter(v as Filter)}>
              <TabsList className="h-8">
                <TabsTrigger value="all" className="text-xs">{t('tasks.filterAll')}</TabsTrigger>
                <TabsTrigger value="running" className="text-xs">{t('tasks.filterRunning')}</TabsTrigger>
                <TabsTrigger value="done" className="text-xs">{t('tasks.filterDone')}</TabsTrigger>
              </TabsList>
            </Tabs>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto p-2">
            {loading ? (
              <div className="space-y-2 p-1">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-[74px] w-full rounded-xl" />
                ))}
              </div>
            ) : visible.length === 0 ? (
              <EmptyState
                icon={Inbox}
                title={t('tasks.empty')}
                hint={t('tasks.emptyHint')}
                action={
                  can('tasks.run') && (
                  <Button size="sm" variant="outline" onClick={onCreate}>
                    <Plus /> {t('tasks.create')}
                  </Button>
                  )
                }
              />
            ) : (
              <motion.ul layout className="space-y-1">
                <AnimatePresence initial={false}>
                  {visible.map((task) => {
                    const active = selected === task.id
                    return (
                      <motion.li
                        key={task.id}
                        layout
                        initial={{ opacity: 0, scale: 0.97 }}
                        animate={{ opacity: 1, scale: 1 }}
                        exit={{ opacity: 0, scale: 0.97 }}
                        transition={{ type: 'spring', stiffness: 400, damping: 32 }}
                      >
                        <button
                          onClick={() => setSelected(task.id)}
                          className={cn(
                            'relative w-full rounded-xl p-3 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring',
                            !active && 'hover:bg-muted/60',
                          )}
                        >
                          {active && (
                            <motion.span
                              layoutId="task-active"
                              transition={{ type: 'spring', stiffness: 420, damping: 36 }}
                              className="absolute inset-0 rounded-xl border border-primary/30 bg-primary/8"
                            />
                          )}
                          <div className="relative flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <div className="truncate text-sm font-medium">{task.name}</div>
                              <div className="font-mono text-[11px] text-muted-foreground">{task.id}</div>
                            </div>
                            <StatusBadge status={task.status} />
                          </div>
                          {isWaitingToRetry(task) && (
                            <div className="relative mt-1 text-[11px] text-warning">{t('tasks.waitingRetry', { next: task.attempt + 1, max: task.max_attempts })}</div>
                          )}
                          {task.error && !isWaitingToRetry(task) && <div className="relative mt-1 truncate text-[11px] text-destructive" title={task.error}>{task.error}</div>}
                          <div className="relative mt-3 flex items-center gap-2">
                            <ProgressBar value={task.progress} className="flex-1" />
                            <span className="w-9 text-right text-[11px] text-muted-foreground tabular-nums">{task.progress}%</span>
                          </div>
                        </button>
                      </motion.li>
                    )
                  })}
                </AnimatePresence>
              </motion.ul>
            )}
          </div>
        </MotionCard>

        {/* logs */}
        <MotionCard variants={item} className="flex min-h-[320px] flex-col gap-0 overflow-hidden rounded-2xl py-0 shadow-soft lg:col-span-3">
          <div className="flex h-[57px] items-center gap-2 border-b px-4">
            <Terminal className="size-4 text-muted-foreground" />
            <span className="text-sm font-semibold">{t('tasks.logs')}</span>
            {current && <span className="truncate font-mono text-xs text-muted-foreground">· {current.id}</span>}
            {current && (
              <div className="ml-auto flex items-center gap-2">
                <StatusBadge status={current.status} />
                {ACTIVE_STATUSES.includes(current.status) && can('tasks.stop') && (
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <Button size="icon-sm" variant="ghost" className="text-destructive hover:bg-destructive/10 hover:text-destructive" onClick={() => stop.mutate(current.id)}
                        aria-label={t('tasks.stop')}>
                        <Square />
                      </Button>
                    </TooltipTrigger>
                    <TooltipContent>{t('tasks.stop')}</TooltipContent>
                  </Tooltip>
                )}
                {canRetry(current) && can('tasks.run') && (
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <Button size="icon-sm" variant="ghost" onClick={() => retry.mutate(current.id)} disabled={retry.isPending} aria-label={t('tasks.retry')}>
                        <RotateCcw />
                      </Button>
                    </TooltipTrigger>
                    <TooltipContent>{t('tasks.retry')}</TooltipContent>
                  </Tooltip>
                )}
              </div>
            )}
          </div>
          <div ref={logRef} className="min-h-0 flex-1 overflow-auto bg-muted/30 p-4 font-mono text-xs leading-6 dark:bg-black/30">
            {!selected ? (
              <EmptyState icon={Terminal} title={t('tasks.selectHint')} />
            ) : logs.length === 0 ? (
              <div className="flex items-center gap-2 text-muted-foreground">
                <span className="size-1.5 animate-pulse rounded-full bg-primary" />
                {t('tasks.waiting')}
              </div>
            ) : (
              logs.map(({ seq, line }) => (
                <motion.div
                  key={seq}
                  initial={{ opacity: 0, x: -4 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.15 }}
                  className={cn('flex gap-4 rounded px-1 hover:bg-muted/60', line.startsWith('ERROR') ? 'text-destructive' : 'text-foreground/85')}
                >
                  <span className="w-6 shrink-0 text-right text-muted-foreground/50 select-none tabular-nums">{seq}</span>
                  <span className="break-all">{line}</span>
                </motion.div>
              ))
            )}
          </div>
        </MotionCard>
      </div>
    </div>
  )
}
