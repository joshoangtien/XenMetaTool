import type { Task } from '@/modules/tasks'

export type OnError = 'stop' | 'continue' | 'branch'

export type WfNode = {
  id: string
  type: string
  name: string
  params: Record<string, unknown>
  position: { x: number; y: number }
  onError?: OnError
}

export type WfEdge = { id: string; source: string; target: string; sourceHandle?: string | null }

export type WorkflowSummary = {
  id: string
  name: string
  description: string
  enabled: boolean
  trigger: string
  schedule_minutes: number | null
  next_run_at: string | null
  webhook_key: string | null
  last_run_at: string | null
  last_status: string | null
  created_at: string
  updated_at: string
  node_count: number
}

export type Workflow = Omit<WorkflowSummary, 'node_count'> & { nodes: WfNode[]; edges: WfEdge[] }

export type WorkflowBody = { name: string; description: string; nodes: WfNode[]; edges: WfEdge[]; enabled: boolean }

export type Run = Task & { trigger: string; workflow_id?: string }

export type LogLine = { seq: number; line: string }

export type NodeReport = { status: 'running' | 'done' | 'failed'; runs: number; output?: unknown; error?: string | null; ms?: number; logs?: LogLine[] }

export type RunDetail = { run: Run; nodes: Record<string, NodeReport>; logs: LogLine[]; iteration: number; repeat: number }

export type RunEvent = { workflow_id: string; run_id: string }

export type LogEvent = RunEvent & { node_id: string | null; seq: number; line: string }

export type RunOptions = {
  input?: unknown
  repeat?: number
  interval?: number
  continue_on_error?: boolean
  /** Run from trigger up to this node (or only this node if disconnected). */
  until_node?: string
}

export type SavedRow = { id: number; run_id: string | null; created_at: string; data: Record<string, unknown> }

export type RecordsPage = { total: number; columns: string[]; rows: SavedRow[] }
