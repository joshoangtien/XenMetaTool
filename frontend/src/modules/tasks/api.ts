import { api } from '@/core/api'
import type { LogLine, Task, TaskStats } from './types'

export const tasksApi = {
  list: (limit = 200) => api<Task[]>(`/tasks?limit=${limit}`),
  stats: () => api<TaskStats>('/tasks/stats'),
  create: (body: { name: string; job?: string; params?: Record<string, unknown> }) => api<Task>('/tasks', { method: 'POST', json: body }),
  stop: (id: string) => api<{ ok: boolean }>(`/tasks/${encodeURIComponent(id)}/stop`, { method: 'POST' }),
  retry: (id: string) => api<{ ok: boolean }>(`/tasks/${encodeURIComponent(id)}/retry`, { method: 'POST' }),
  logs: (id: string, after = 0) => api<LogLine[]>(`/tasks/${encodeURIComponent(id)}/logs?after=${after}`),
}

export const taskKeys = {
  all: ['tasks'] as const,
  list: () => [...taskKeys.all, 'list'] as const,
  stats: () => [...taskKeys.all, 'stats'] as const,
}
