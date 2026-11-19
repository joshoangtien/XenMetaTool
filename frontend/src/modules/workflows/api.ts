import { api, ApiError, apiFetch } from '@/core/api'
import type { RecordsPage, Run, RunDetail, RunOptions, Workflow, WorkflowBody, WorkflowSummary } from './types'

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
  run: ({ id, input, ...options }: { id: string } & RunOptions) =>
    api<Run>(`/workflows/${enc(id)}/run`, { method: 'POST', json: { input: input ?? {}, ...options } }),
  runs: (id: string) => api<Run[]>(`/workflows/${enc(id)}/runs`),
  runDetail: (runId: string) => api<RunDetail>(`/workflows/runs/${enc(runId)}`),
  stopRun: (runId: string) => api<{ ok: boolean }>(`/tasks/${enc(runId)}/stop`, { method: 'POST' }),
  /** a browser step's screenshot, as an object URL (the endpoint needs the bearer token, so no plain <img src>) */
  file: async (runId: string, name: string) => {
    const res = await apiFetch(`/workflows/runs/${enc(runId)}/files/${enc(name)}`)
    if (!res.ok) throw new ApiError(res.status, res.statusText)
    return URL.createObjectURL(await res.blob())
  },
  records: (id: string) => api<RecordsPage>(`/workflows/${enc(id)}/records?limit=500`),
  exportRecords: async (id: string) => {
    const res = await apiFetch(`/workflows/${enc(id)}/records.csv`, { timeoutMs: 120_000 })
    if (!res.ok) throw new ApiError(res.status, res.statusText)
    return res.blob()
  },
  exportRecordsTxt: async (id: string, cols: string[]) => {
    const q = cols.length ? `?cols=${enc(cols.join(','))}` : ''
    const res = await apiFetch(`/workflows/${enc(id)}/records.txt${q}`, { timeoutMs: 120_000 })
    if (!res.ok) throw new ApiError(res.status, res.statusText)
    return res.blob()
  },
  clearRecords: (id: string) => api<{ deleted: number }>(`/workflows/${enc(id)}/records`, { method: 'DELETE' }),
  /** for choosing an account profile; fails quietly without accounts.read */
  accounts: () => api<{ id: string; email: string; platform: string }[]>('/accounts'),
  /** for the Account action node; fails quietly when the accounts module is off */
  platforms: () => api<PlatformOption[]>('/accounts/platforms'),
  /** same list as Hộp thư tạm (Guerrilla domains); fails quietly without mail.use */
  mailDomains: () => api<string[]>('/mail/domains'),
}

export const workflowKeys = {
  all: ['workflows'] as const,
  list: () => [...workflowKeys.all, 'list'] as const,
  detail: (id: string) => [...workflowKeys.all, 'detail', id] as const,
  runs: (id: string) => [...workflowKeys.all, 'runs', id] as const,
  run: (runId: string) => [...workflowKeys.all, 'run', runId] as const,
  platforms: () => [...workflowKeys.all, 'platforms'] as const,
  accounts: () => [...workflowKeys.all, 'accounts'] as const,
  mailDomains: () => [...workflowKeys.all, 'mailDomains'] as const,
  records: (id: string) => [...workflowKeys.all, 'records', id] as const,
}
