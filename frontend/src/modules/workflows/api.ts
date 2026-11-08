import { api } from '@/core/api'
import type { Run, RunDetail, Workflow, WorkflowBody, WorkflowSummary } from './types'

const enc = encodeURIComponent

export type PlatformOption = { key: string; label: string; actions: { id: string; labels: Record<string, string> }[] }

export const workflowsApi = {
  list: () => api<WorkflowSummary[]>('/workflows'),
  get: (id: string) => api<Workflow>(`/workflows/${enc(id)}`),
  create: (body: WorkflowBody) => api<Workflow>('/workflows', { method: 'POST', json: body }),
  save: ({ id, ...body }: WorkflowBody & { id: string }) => api<Workflow>(`/workflows/${enc(id)}`, { method: 'PUT', json: body }),
  setEnabled: ({ id, enabled }: { id: string; enabled: boolean }) =>
    api<WorkflowSummary>(`/workflows/${enc(id)}/enabled`, { method: 'POST', json: { enabled } }),
  duplicate: (id: string) => api<Workflow>(`/workflows/${enc(id)}/duplicate`, { method: 'POST' }),
  remove: (id: string) => api<{ ok: boolean }>(`/workflows/${enc(id)}`, { method: 'DELETE' }),
  run: ({ id, input }: { id: string; input?: unknown }) => api<Run>(`/workflows/${enc(id)}/run`, { method: 'POST', json: { input: input ?? {} } }),
  runs: (id: string) => api<Run[]>(`/workflows/${enc(id)}/runs`),
  runDetail: (runId: string) => api<RunDetail>(`/workflows/runs/${enc(runId)}`),
  stopRun: (runId: string) => api<{ ok: boolean }>(`/tasks/${enc(runId)}/stop`, { method: 'POST' }),
  /** for the Account action node; fails quietly when the accounts module is off */
  platforms: () => api<PlatformOption[]>('/accounts/platforms'),
}

export const workflowKeys = {
  all: ['workflows'] as const,
  list: () => [...workflowKeys.all, 'list'] as const,
  detail: (id: string) => [...workflowKeys.all, 'detail', id] as const,
  runs: (id: string) => [...workflowKeys.all, 'runs', id] as const,
  run: (runId: string) => [...workflowKeys.all, 'run', runId] as const,
  platforms: () => [...workflowKeys.all, 'platforms'] as const,
}
