import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { describeError } from '@/core/i18n/errors'
import { useFallbackInterval, useRealtimeEvent } from '@/core/realtime'
import { tasksApi, taskKeys } from './api'
import { mergeLines, upsertTask } from './lib'
import type { LogEvent, LogLine, Task } from './types'

export function useTasks() {
  const interval = useFallbackInterval()
  return useQuery({ queryKey: taskKeys.list(), queryFn: () => tasksApi.list(), refetchInterval: interval })
}

export function useTaskStats() {
  const interval = useFallbackInterval()
  return useQuery({ queryKey: taskKeys.stats(), queryFn: tasksApi.stats, refetchInterval: interval })
}

export function useCreateTask() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => tasksApi.create({ name: t('tasks.demoName') }),
    onSuccess: (task) => {
      qc.setQueryData<Task[]>(taskKeys.list(), (list) => upsertTask(list, task))
      toast.success(t('tasks.created'), { description: task.id })
    },
    onError: (e) => toast.error(t('common.error'), { description: describeError(e) }),
  })
}

export function useStopTask() {
  const { t } = useTranslation()
  return useMutation({
    mutationFn: tasksApi.stop,
    onSuccess: (_, id) => toast(t('tasks.stopped'), { description: id }),
    onError: (e) => toast.error(t('common.error'), { description: describeError(e) }),
  })
}

export function useRetryTask() {
  const { t } = useTranslation()
  return useMutation({
    mutationFn: tasksApi.retry,
    onSuccess: (_, id) => toast(t('tasks.retried'), { description: id }),
    onError: (e) => toast.error(t('common.error'), { description: describeError(e) }),
  })
}

/** History from the API + live `task.log` events, merged by sequence number. */
export function useTaskLogs(taskId: string | null) {
  const [state, setState] = useState<{ id: string | null; lines: LogLine[] }>({ id: taskId, lines: [] })
  // reset synchronously when the selection changes (no flash of the previous task's logs)
  const lines = state.id === taskId ? state.lines : []
  if (state.id !== taskId) setState({ id: taskId, lines: [] })

  useEffect(() => {
    if (!taskId) return
    let cancelled = false
    tasksApi
      .logs(taskId)
      .then((history) => !cancelled && setState((s) => (s.id === taskId ? { id: taskId, lines: mergeLines(s.lines, history) } : s)))
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [taskId])

  useRealtimeEvent<LogEvent>('task.log', ({ data }) => {
    if (data.task_id !== taskId) return
    setState((s) => (s.id === taskId ? { id: taskId, lines: mergeLines(s.lines, [data]) } : s))
  })

  return lines
}

/** Mounted once by the shell: keeps the task cache in sync with server events (no polling). */
export function useTasksRealtime() {
  const qc = useQueryClient()
  useRealtimeEvent<Task>('task.', ({ topic, data }) => {
    if (topic !== 'task.created' && topic !== 'task.updated') return
    const prev = qc.getQueryData<Task[]>(taskKeys.list())?.find((x) => x.id === data.id)
    qc.setQueryData<Task[]>(taskKeys.list(), (list) => (list ? upsertTask(list, data) : list))
    // stats only change with status, not with every progress tick
    if (!prev || prev.status !== data.status) void qc.invalidateQueries({ queryKey: taskKeys.stats() })
  })
}
