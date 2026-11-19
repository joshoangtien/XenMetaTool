import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { describeError } from '@/core/i18n/errors'
import { useFallbackInterval, useRealtimeEvent } from '@/core/realtime'
import { workflowsApi, workflowKeys } from './api'
import { appendLog } from './lib'
import type { LogEvent, RunDetail, RunEvent } from './types'

const ACTIVE = new Set(['pending', 'running'])

export function useWorkflows() {
  const interval = useFallbackInterval()
  return useQuery({ queryKey: workflowKeys.list(), queryFn: workflowsApi.list, refetchInterval: interval })
}

export function useWorkflow(id: string | null) {
  return useQuery({ queryKey: workflowKeys.detail(id ?? ''), queryFn: () => workflowsApi.get(id!), enabled: !!id, staleTime: Infinity })
}

export function useRuns(id: string | null) {
  const interval = useFallbackInterval()
  return useQuery({ queryKey: workflowKeys.runs(id ?? ''), queryFn: () => workflowsApi.runs(id!), enabled: !!id, refetchInterval: interval })
}

export function useRunDetail(runId: string | null) {
  const qc = useQueryClient()
  // step lines arrive live, between the node-level refreshes
  useRealtimeEvent<LogEvent>('workflows.log', ({ data }) => {
    if (!runId || data.run_id !== runId) return
    qc.setQueryData<RunDetail>(workflowKeys.run(runId), (d) => (d ? appendLog(d, data) : d))
  })
  return useQuery({
    queryKey: workflowKeys.run(runId ?? ''),
    queryFn: () => workflowsApi.runDetail(runId!),
    enabled: !!runId,
    // events drive updates; this only covers a dropped stream while a run is still going
    refetchInterval: (q) => (q.state.data && ACTIVE.has(q.state.data.run.status) ? 5000 : false),
  })
}

export function useRecords(id: string, enabled: boolean) {
  const interval = useFallbackInterval()
  return useQuery({ queryKey: workflowKeys.records(id), queryFn: () => workflowsApi.records(id), enabled, refetchInterval: interval })
}

export function useClearRecords() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: workflowsApi.clearRecords,
    onSuccess: (r, id) => {
      toast.success(t('workflows.records.cleared', { count: r.deleted }))
      return qc.invalidateQueries({ queryKey: workflowKeys.records(id) })
    },
    onError: (e) => toast.error(t('common.error'), { description: describeError(e) }),
  })
}

export function useAccountsList(enabled: boolean) {
  return useQuery({ queryKey: workflowKeys.accounts(), queryFn: workflowsApi.accounts, enabled, staleTime: 60_000, retry: false })
}

export function usePlatforms() {
  return useQuery({ queryKey: workflowKeys.platforms(), queryFn: workflowsApi.platforms, staleTime: 60_000, retry: false })
}

export function useMailDomains(enabled = true) {
  return useQuery({
    queryKey: workflowKeys.mailDomains(),
    queryFn: workflowsApi.mailDomains,
    enabled,
    staleTime: Infinity,
    retry: false,
  })
}

function useMutate<A, R>(fn: (a: A) => Promise<R>, success?: (r: R, a: A) => string | void) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: (r, a) => {
      const msg = success?.(r, a)
      if (msg) toast.success(msg)
      return qc.invalidateQueries({ queryKey: workflowKeys.list() })
    },
    onError: (e) => toast.error(t('common.error'), { description: describeError(e) }),
  })
}

export function useWorkflowActions() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  return {
    create: useMutate(workflowsApi.create),
    save: useMutate(workflowsApi.save, (w) => {
      qc.setQueryData(workflowKeys.detail(w.id), w)
      return t('workflows.saved')
    }),
    setEnabled: useMutate(workflowsApi.setEnabled, (w) => {
      void qc.invalidateQueries({ queryKey: workflowKeys.detail(w.id) })
      return w.enabled ? t('workflows.enabledToast') : t('workflows.disabledToast')
    }),
    duplicate: useMutate(workflowsApi.duplicate, () => t('workflows.duplicated')),
    remove: useMutate(workflowsApi.remove, () => t('workflows.deleted')),
    run: useMutate(workflowsApi.run, (r) => {
      void qc.invalidateQueries({ queryKey: workflowKeys.runs(r.workflow_id ?? '') })
      return t('workflows.started')
    }),
    stopRun: useMutate(workflowsApi.stopRun, () => t('workflows.stopped')),
  }
}

/** Mounted once by the shell: list and run views follow server events. */
export function useWorkflowsRealtime() {
  const qc = useQueryClient()
  useRealtimeEvent('workflows.changed', () => void qc.invalidateQueries({ queryKey: workflowKeys.list() }))
  useRealtimeEvent<{ workflow_id: string }>('workflows.records', ({ data }) => {
    void qc.invalidateQueries({ queryKey: workflowKeys.records(data.workflow_id) })
  })
  useRealtimeEvent<RunEvent>('workflows.run', ({ data }) => {
    void qc.invalidateQueries({ queryKey: workflowKeys.runs(data.workflow_id) })
    void qc.invalidateQueries({ queryKey: workflowKeys.run(data.run_id) })
  })
}
