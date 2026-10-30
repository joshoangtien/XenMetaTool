import { lazy } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { ListTodo, Plus } from 'lucide-react'
import { defineModule } from '@/core/module'
import { useCreateTask, useTasksRealtime } from './hooks'
import i18n from './i18n'

export default defineModule({
  id: 'tasks',
  path: '/tasks',
  page: lazy(() => import('./page')),
  permission: 'tasks.read',
  nav: { group: 'workspace', icon: ListTodo, order: 30 },
  i18n,
  backend: 'tasks',
  useRealtime: useTasksRealtime,
  useCommands: () => {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const create = useCreateTask()
    return [{ id: 'tasks.new', permission: 'tasks.run', label: t('tasks.newTask'), icon: Plus, run: () => create.mutateAsync().then(() => navigate('/tasks')) }]
  },
})

// ---- public API for other modules ----
export { StatusBadge } from './components/status-badge'
export { useCreateTask, useTaskStats, useTasks } from './hooks'
export type { Task, TaskStats, TaskStatus } from './types'
export type { TasksMessages } from './i18n'
