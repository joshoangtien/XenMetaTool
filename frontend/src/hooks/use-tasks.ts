import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { api, type Task } from '@/lib/api'
import { usePoll } from '@/hooks/use-poll'

export function useTasks(interval = 2000) {
  const { t } = useTranslation()
  const { data, error, refresh } = usePoll(() => api<Task[]>('/tasks'), interval)

  const create = useCallback(async () => {
    try {
      const task = await api<Task>('/tasks', { method: 'POST', body: JSON.stringify({ name: t('tasks.demoName') }) })
      toast.success(t('tasks.created'), { description: task.id })
      refresh()
      return task
    } catch (e) {
      toast.error(t('common.error'), { description: String(e) })
    }
  }, [t, refresh])

  const stop = useCallback(
    async (id: string) => {
      try {
        await api(`/tasks/${id}/stop`, { method: 'POST' })
        toast(t('tasks.stopped'), { description: id })
        refresh()
      } catch (e) {
        toast.error(t('common.error'), { description: String(e) })
      }
    },
    [t, refresh],
  )

  return { tasks: data ?? [], loading: data === null && !error, error, create, stop, refresh }
}
