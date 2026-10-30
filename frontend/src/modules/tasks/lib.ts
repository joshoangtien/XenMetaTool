import type { LogLine, Task } from './types'

/** Merge log lines by `seq` (history + live events can overlap or arrive out of order). */
export function mergeLines(current: LogLine[], incoming: LogLine[]): LogLine[] {
  if (!incoming.length) return current
  const last = current.at(-1)?.seq ?? 0
  // fast path: live events normally arrive in order
  if (incoming.every((l, i) => l.seq > (i ? incoming[i - 1].seq : last))) return [...current, ...incoming]
  const bySeq = new Map(current.map((l) => [l.seq, l]))
  for (const l of incoming) bySeq.set(l.seq, l)
  return [...bySeq.values()].sort((a, b) => a.seq - b.seq)
}

/** Failed before and queued again by itself: `pending` alone would read as "hasn't started". */
export const isWaitingToRetry = (t: Pick<Task, 'status' | 'attempt'>) => t.status === 'pending' && t.attempt > 0

export const canRetry = (t: Pick<Task, 'status'>) => t.status === 'failed' || t.status === 'stopped'

/** Insert or replace a task in a newest-first list. */
export function upsertTask(list: Task[] | undefined, task: Task): Task[] {
  if (!list) return [task]
  const i = list.findIndex((t) => t.id === task.id)
  if (i === -1) return [task, ...list]
  const next = list.slice()
  next[i] = task
  return next
}
