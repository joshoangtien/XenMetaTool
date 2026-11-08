import { memo } from 'react'
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { useTranslation } from 'react-i18next'
import { AlertTriangle, CheckCircle2, Loader2, XCircle } from 'lucide-react'
import { cn } from '@/shared/lib/utils'
import { isTrigger, nodeDef } from '../nodes'
import { outputsOf } from '../lib'
import type { NodeReport, WfNode } from '../types'

export type FlowNodeData = { node: WfNode; report?: NodeReport }
export type FlowNode = Node<FlowNodeData, 'wf'>

const HANDLE_TONE: Record<string, string> = {
  true: '!bg-success',
  false: '!bg-destructive',
  error: '!bg-destructive',
  item: '!bg-warning',
  done: '!bg-info',
  success: '!bg-success',
  failure: '!bg-destructive',
}

function StatusIcon({ report }: { report?: NodeReport }) {
  if (!report) return null
  if (report.status === 'running') return <Loader2 className="size-3.5 animate-spin text-info" />
  if (report.status === 'failed') return <XCircle className="size-3.5 text-destructive" />
  return <CheckCircle2 className="size-3.5 text-success" />
}

function FlowNodeView({ data, selected }: NodeProps<FlowNode>) {
  const { t } = useTranslation()
  const { node, report } = data
  const def = nodeDef(node.type)
  const Icon = def?.icon ?? AlertTriangle
  const outputs = outputsOf(node)
  const label = def ? t(`workflows.nodes.${def.key}.label` as 'workflows.nodes.log.label') : node.type
  const trigger = isTrigger(node.type)

  return (
    <div
      className={cn(
        'relative w-[210px] rounded-xl border bg-card text-card-foreground shadow-sm transition-[box-shadow,border-color]',
        trigger && 'rounded-l-[28px]',
        selected ? 'border-primary shadow-md ring-2 ring-primary/25' : 'hover:border-foreground/25',
        report?.status === 'failed' && 'border-destructive/60',
        report?.status === 'done' && !selected && 'border-success/50',
        report?.status === 'running' && 'border-info/60',
      )}
    >
      {!trigger && <Handle type="target" position={Position.Left} className="!size-3 !border-2 !border-background !bg-muted-foreground" />}
      <div className="flex items-center gap-2.5 p-2.5">
        <div className={cn('grid size-9 shrink-0 place-items-center rounded-lg', def?.tone ?? 'bg-destructive/15 text-destructive')}>
          <Icon className="size-4.5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] leading-tight font-medium">{node.name || label}</div>
          <div className="truncate font-mono text-[10px] text-muted-foreground">{node.id}</div>
        </div>
        <StatusIcon report={report} />
      </div>
      {report && (report.runs > 1 || report.ms !== undefined) && (
        <div className="absolute -top-2.5 right-2 rounded-full border bg-background px-1.5 text-[10px] text-muted-foreground tabular-nums">
          {report.runs > 1 && `×${report.runs} · `}
          {report.ms ?? 0}ms
        </div>
      )}
      {outputs.map((out, i) => {
        const top = outputs.length === 1 ? 50 : 22 + (i * 56) / Math.max(1, outputs.length - 1)
        return (
          <div key={out}>
            <Handle
              id={out}
              type="source"
              position={Position.Right}
              style={{ top: `${top}%` }}
              className={cn('!size-3 !border-2 !border-background !bg-muted-foreground', HANDLE_TONE[out])}
            />
            {out !== 'main' && (
              <span className="pointer-events-none absolute left-full ml-2 -translate-y-1/2 text-[10px] font-medium whitespace-nowrap text-muted-foreground" style={{ top: `${top}%` }}>
                {t(`workflows.outputs.${out}` as 'workflows.outputs.true')}
              </span>
            )}
          </div>
        )
      })}
    </div>
  )
}

export const FlowNodeCard = memo(FlowNodeView)
