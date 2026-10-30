export type TaskStatus = 'pending' | 'running' | 'done' | 'failed' | 'stopped'
export const ACTIVE_STATUSES: readonly TaskStatus[] = ['pending', 'running']

export type Task = {
  id: string
  name: string
  job: string
  params: Record<string, unknown>
  status: TaskStatus
  progress: number
  error: string | null
  created_at: string
  finished_at: string | null
}

export type TaskStats = Record<TaskStatus | 'total', number>
export type LogLine = { seq: number; line: string }
export type LogEvent = LogLine & { task_id: string }
