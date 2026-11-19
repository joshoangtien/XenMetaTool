import { useCallback, useEffect, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent } from 'react'
import {
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  Background,
  BackgroundVariant,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  reconnectEdge,
  useReactFlow,
  type Connection,
  type Edge,
  type EdgeChange,
  type IsValidConnection,
  type Node as RfNode,
  type NodeChange,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { ArrowLeft, Copy, Download, Loader2, Play, Save, Scissors, Trash2, Unlink } from 'lucide-react'
import { getBaseUrl } from '@/core/api'
import { useCan } from '@/core/auth'
import { saveFile } from '@/core/platform'
import { useTheme } from '@/core/theme'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Switch } from '@/shared/components/ui/switch'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'
import { cn } from '@/shared/lib/utils'
import { useRunDetail, useWorkflowActions } from '../hooks'
import { exportable, freeSpot, graphIssues, newNode, pruneEdges, reachableFrom, upstreamOf, webhookUrl, wouldCycle } from '../lib'
import { isTrigger, NODE_DEFS, nodeDef } from '../nodes'
import type { RunOptions, WfEdge, WfNode, Workflow, WorkflowBody } from '../types'
import { FlowNodeCard, type FlowNode } from './flow-node'
import { NodeConfig } from './node-config'
import { Palette } from './palette'
import { RunConsole } from './run-console'
import { RunDialog } from './run-dialog'
import { RecordsPanel } from './records-panel'
import { RunsPanel } from './runs-panel'

const nodeTypes = { wf: FlowNodeCard }
const EDGE_COLOR: Record<string, string> = { true: 'var(--success)', false: 'var(--destructive)', error: 'var(--destructive)', item: 'var(--warning)', done: 'var(--info)', success: 'var(--success)', failure: 'var(--destructive)' }

const toFlowNode = (n: WfNode): FlowNode => ({ id: n.id, type: 'wf', position: n.position, data: { node: n } })
const toFlowEdge = (e: WfEdge): Edge => ({ id: e.id, source: e.source, target: e.target, sourceHandle: e.sourceHandle ?? 'main' })
const fromFlow = (nodes: FlowNode[]): WfNode[] => nodes.map((n) => ({ ...n.data.node, position: { x: Math.round(n.position.x), y: Math.round(n.position.y) } }))
const fromFlowEdges = (edges: Edge[]): WfEdge[] => edges.map((e) => ({ id: e.id, source: e.source, target: e.target, sourceHandle: e.sourceHandle ?? 'main' }))

const snapshot = (b: Omit<WorkflowBody, 'enabled'>) => JSON.stringify([b.name, b.description, b.nodes, b.edges])

function Canvas({ workflow, onBack }: { workflow: Workflow; onBack: () => void }) {
  const { t } = useTranslation()
  const can = useCan()
  const { resolved } = useTheme()
  const flow = useReactFlow()
  const actions = useWorkflowActions()
  const editable = can('workflows.write')

  const [name, setName] = useState(workflow.name)
  const description = workflow.description
  const [rfNodes, setRfNodes] = useState<FlowNode[]>(() => workflow.nodes.map(toFlowNode))
  const [rfEdges, setRfEdges] = useState<Edge[]>(() => workflow.edges.map(toFlowEdge))
  const [saved, setSaved] = useState(() => snapshot(workflow))
  const [selected, setSelected] = useState<string | null>(null)
  const [configOpen, setConfigOpen] = useState(false)
  const [tab, setTab] = useState<'runs' | 'data'>('runs')
  const [runId, setRunId] = useState<string | null>(null)
  const [runOpen, setRunOpen] = useState(false)
  const [consoleOpen, setConsoleOpen] = useState(false)
  const [menu, setMenu] = useState<{ x: number; y: number; kind: 'node' | 'edge'; id: string } | null>(null)
  const canvasRef = useRef<HTMLDivElement>(null)
  const [drag, setDrag] = useState<{ type: string; ox: number; oy: number; x: number; y: number; moved: boolean } | null>(null)
  // always the latest nodes, so a new id is never computed from a stale snapshot (would collide)
  const rfNodesRef = useRef(rfNodes)
  useEffect(() => {
    rfNodesRef.current = rfNodes
  }, [rfNodes])

  const nodes = useMemo(() => fromFlow(rfNodes), [rfNodes])
  const edges = useMemo(() => fromFlowEdges(rfEdges), [rfEdges])
  const body: WorkflowBody = { name: name.trim() || workflow.name, description, nodes, edges, enabled: workflow.enabled }
  const dirty = snapshot(body) !== saved
  const trigger = nodes.find((n) => isTrigger(n.type))
  const { data: run } = useRunDetail(runId)
  const reports = run?.nodes

  // ---- graph edits ----

  const onNodesChange = useCallback((changes: NodeChange<FlowNode>[]) => {
    setRfNodes((ns) => applyNodeChanges(changes, ns))
    for (const c of changes) {
      if (c.type === 'select') {
        if (c.selected) setSelected(c.id)
        else setSelected((s) => (s === c.id ? null : s))
      }
      if (c.type === 'remove') {
        setSelected((s) => (s === c.id ? null : s))
        setConfigOpen(false)
      }
    }
  }, [])
  const onEdgesChange = useCallback((changes: EdgeChange[]) => setRfEdges((es) => applyEdgeChanges(changes, es)), [])

  const isValidConnection: IsValidConnection = useCallback(
    (c) => !!c.source && !!c.target && !wouldCycle(fromFlowEdges(rfEdges), c.source, c.target),
    [rfEdges],
  )
  const onConnect = useCallback((c: Connection) => {
    const handle = c.sourceHandle ?? 'main'
    setRfEdges((es) => addEdge({ ...c, sourceHandle: handle, id: `e_${c.source}_${handle}_${c.target}` }, es))
  }, [])

  const patchNode = (id: string, patch: Partial<WfNode>) => {
    const next = rfNodes.map((n) => (n.id === id ? { ...n, data: { ...n.data, node: { ...n.data.node, ...patch } } } : n))
    setRfNodes(next)
    // switching the error branch off removes its connections
    if ('onError' in patch) setRfEdges((es) => pruneEdges(fromFlow(next), fromFlowEdges(es)).map(toFlowEdge))
  }

  const deleteNode = (id: string) => {
    setRfNodes((ns) => ns.filter((n) => n.id !== id))
    setRfEdges((es) => es.filter((e) => e.source !== id && e.target !== id))
    setSelected(null)
    setConfigOpen(false)
  }

  const duplicateNode = (id: string) => {
    const src = rfNodesRef.current.find((n) => n.id === id)
    if (!src || isTrigger(src.data.node.type)) return // only one trigger per workflow
    const live = fromFlow(rfNodesRef.current)
    const copy = newNode(src.data.node.type, src.data.node.name, live, freeSpot({ x: src.position.x + 40, y: src.position.y + 60 }, live))
    copy.params = structuredClone(src.data.node.params)
    copy.onError = src.data.node.onError
    setRfNodes((ns) => [...ns.map((n) => ({ ...n, selected: false })), { ...toFlowNode(copy), selected: true }])
    setSelected(copy.id)
    setConfigOpen(true)
  }

  const disconnectNode = (id: string) => setRfEdges((es) => es.filter((e) => e.source !== id && e.target !== id))
  const deleteEdge = (id: string) => setRfEdges((es) => es.filter((e) => e.id !== id))

  // drag an arrow's end onto another node to re-route it; drop it on empty space to remove it
  const reconnected = useRef(true)
  const onReconnectStart = useCallback(() => {
    reconnected.current = false
  }, [])
  const onReconnect = useCallback((oldEdge: Edge, conn: Connection) => {
    reconnected.current = true
    setRfEdges((es) => reconnectEdge(oldEdge, { ...conn, sourceHandle: conn.sourceHandle ?? 'main' }, es))
  }, [])
  const onReconnectEnd = useCallback((_: unknown, edge: Edge) => {
    if (!reconnected.current) setRfEdges((es) => es.filter((e) => e.id !== edge.id))
    reconnected.current = true
  }, [])

  const closeMenu = useCallback(() => setMenu(null), [])
  useEffect(() => {
    if (!menu) return
    const close = () => setMenu(null)
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && close()
    const id = window.setTimeout(() => {
      window.addEventListener('click', close)
      window.addEventListener('contextmenu', close)
      window.addEventListener('scroll', close, true)
      window.addEventListener('keydown', onKey)
    }, 0)
    return () => {
      window.clearTimeout(id)
      window.removeEventListener('click', close)
      window.removeEventListener('contextmenu', close)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('keydown', onKey)
    }
  }, [menu])
  const openNodeMenu = useCallback(
    (e: ReactMouseEvent, node: RfNode) => {
      if (!editable) return
      e.preventDefault()
      setSelected(node.id)
      setMenu({ x: e.clientX, y: e.clientY, kind: 'node', id: node.id })
    },
    [editable],
  )
  const openEdgeMenu = useCallback(
    (e: ReactMouseEvent, edge: Edge) => {
      if (!editable) return
      e.preventDefault()
      setMenu({ x: e.clientX, y: e.clientY, kind: 'edge', id: edge.id })
    },
    [editable],
  )

  const add = (type: string, position?: { x: number; y: number }) => {
    const label = t(`workflows.nodes.${nodeDef(type)!.key}.label` as 'workflows.nodes.log.label')
    const from = selected ? rfNodesRef.current.find((n) => n.id === selected) : undefined
    const at = position ?? (from ? { x: from.position.x + 280, y: from.position.y } : flow.screenToFlowPosition({ x: window.innerWidth / 2, y: window.innerHeight / 2 }))
    const live = fromFlow(rfNodesRef.current)
    const node = newNode(type, '', live, position ? at : freeSpot(at, live))
    setRfNodes((ns) => [...ns.map((n) => ({ ...n, selected: false })), { ...toFlowNode(node), selected: true }])
    // clicking a palette item with a node selected chains the new one after it, like n8n's "+"
    const out = from && !position ? (nodeDef(from.data.node.type)?.outputs[0] ?? null) : null
    if (from && out && !isTrigger(type)) {
      setRfEdges((es) => addEdge({ id: `e_${from.id}_${out}_${node.id}`, source: from.id, target: node.id, sourceHandle: out, targetHandle: null }, es))
    }
    setSelected(node.id)
    setConfigOpen(true)
    toast.success(t('workflows.added', { name: label }))
  }

  // pointer-based palette drag (HTML5 drag-and-drop is blocked in Tauri's webview)
  const startPaletteDrag = (type: string, e: ReactPointerEvent) => {
    if (!editable) return
    setDrag({ type, ox: e.clientX, oy: e.clientY, x: e.clientX, y: e.clientY, moved: false })
  }
  useEffect(() => {
    if (!drag) return
    const move = (e: PointerEvent) =>
      setDrag((d) => (d ? { ...d, x: e.clientX, y: e.clientY, moved: d.moved || Math.hypot(e.clientX - d.ox, e.clientY - d.oy) > 5 } : d))
    const up = (e: PointerEvent) => {
      // `drag` is from this effect's closure (the effect re-runs on every move), so it's current.
      // Do the add here, not inside a setDrag updater — React would double-invoke it in StrictMode and add twice.
      const r = canvasRef.current?.getBoundingClientRect()
      const inside = !!r && e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom
      const moved = drag.moved || Math.hypot(e.clientX - drag.ox, e.clientY - drag.oy) > 5
      if (moved && inside) add(drag.type, flow.screenToFlowPosition({ x: e.clientX, y: e.clientY }))
      else if (!moved) add(drag.type) // a plain click: chain after the selected node
      setDrag(null)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    return () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
  }, [drag, flow, editable]) // eslint-disable-line react-hooks/exhaustive-deps

  // ---- save / run ----

  const save = async () => {
    const ids = nodes.map((n) => n.id)
    const dup = ids.find((id, i) => ids.indexOf(id) !== i)
    if (dup) {
      toast.error(t('workflows.issues.duplicateId', { id: dup }))
      return null
    }
    const issues = graphIssues(nodes)
    if (issues.length) {
      toast.error(t(`workflows.issues.${issues[0]}`))
      return null
    }
    const result = await actions.save.mutateAsync({ id: workflow.id, ...body })
    setSaved(snapshot(result))
    return result
  }

  const startRun = async (options: RunOptions) => {
    if (dirty && editable && !(await save())) return
    const r = await actions.run.mutateAsync({ id: workflow.id, ...options })
    setRunOpen(false)
    setRunId(r.id)
    setConsoleOpen(true) // follow the steps as they run
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        if (editable) void save()
      }
    }
    const onUnload = (e: BeforeUnloadEvent) => {
      if (dirty) e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('beforeunload', onUnload)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('beforeunload', onUnload)
    }
  })

  const back = () => {
    if (dirty && !window.confirm(t('workflows.unsavedLeave'))) return
    onBack()
  }

  const exportFile = () => {
    const blob = new Blob([JSON.stringify(exportable(body), null, 2)], { type: 'application/json' })
    void saveFile(blob, `${(body.name || 'workflow').replace(/[^\w-]+/g, '_')}.json`)
  }

  // ---- what the canvas shows ----

  const shownNodes = useMemo(
    () => (reports ? rfNodes.map((n) => (reports[n.id] ? { ...n, data: { ...n.data, report: reports[n.id] } } : n)) : rfNodes),
    [rfNodes, reports],
  )
  const shownEdges = useMemo(
    () =>
      rfEdges.map((e) => {
        const color = EDGE_COLOR[e.sourceHandle ?? 'main']
        const live = reports?.[e.source]?.status === 'running' || (reports?.[e.target]?.status === 'running' && !!reports?.[e.source])
        return { ...e, animated: live, style: { strokeWidth: 2, ...(color ? { stroke: color } : {}) }, markerEnd: { type: MarkerType.ArrowClosed, ...(color ? { color } : {}) } }
      }),
    [rfEdges, reports],
  )

  const current = nodes.find((n) => n.id === selected)
  const upstream = current ? upstreamOf(current.id, edges).map((id) => nodes.find((n) => n.id === id)!).filter(Boolean) : []
  const triggerId = trigger?.id
  const currentConnected = !!(current && triggerId && reachableFrom(triggerId, current.id, edges))
  const hook = workflow.webhook_key ? webhookUrl(getBaseUrl() || window.location.origin, workflow.webhook_key) : null

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {/* toolbar */}
      <div className="flex flex-wrap items-center gap-2">
        <Button size="icon" variant="ghost" onClick={back} aria-label={t('workflows.back')}>
          <ArrowLeft />
        </Button>
        <Input
          value={name}
          onChange={(e) => setName(e.target.value)}
          disabled={!editable}
          maxLength={200}
          className="h-9 w-auto min-w-[200px] flex-1 border-transparent bg-transparent text-lg font-semibold shadow-none hover:border-input focus-visible:border-input sm:max-w-md dark:bg-transparent"
          aria-label={t('workflows.name')}
        />
        {dirty && <span className="rounded-md bg-warning/15 px-2 py-0.5 text-xs text-warning">{t('workflows.unsaved')}</span>}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {editable && trigger && trigger.type !== 'trigger.manual' && (
            <label className="flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs">
              <Switch
                checked={workflow.enabled}
                disabled={actions.setEnabled.isPending || dirty}
                onCheckedChange={(enabled) => actions.setEnabled.mutate({ id: workflow.id, enabled })}
              />
              {workflow.enabled ? t('workflows.active') : t('workflows.inactive')}
            </label>
          )}
          <Tooltip>
            <TooltipTrigger asChild>
              <Button variant="outline" size="icon" onClick={exportFile} aria-label={t('workflows.export')}>
                <Download />
              </Button>
            </TooltipTrigger>
            <TooltipContent>{t('workflows.export')}</TooltipContent>
          </Tooltip>
          {editable && (
            <Button variant="outline" onClick={() => void save()} disabled={!dirty || actions.save.isPending}>
              {actions.save.isPending ? <Loader2 className="animate-spin" /> : <Save />} {t('workflows.save')}
            </Button>
          )}
          {can('workflows.run') && (
            <Button
              onClick={() => setRunOpen(true)}
              disabled={actions.run.isPending || !trigger}
              className="shadow-md shadow-primary/25"
            >
              {actions.run.isPending ? <Loader2 className="animate-spin" /> : <Play />} {t('workflows.run')}
            </Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 lg:h-[calc(100vh-11rem)] lg:min-h-[560px] lg:grid-cols-[220px_minmax(0,1fr)_320px]">
        {editable && (
          <Card className="hidden min-h-0 gap-0 rounded-2xl p-3 shadow-soft lg:flex">
            <Palette hasTrigger={!!trigger} onStartDrag={startPaletteDrag} />
          </Card>
        )}

        <Card className={cn('h-[70vh] min-h-[480px] gap-0 overflow-hidden rounded-2xl p-0 shadow-soft lg:h-auto', !editable && 'lg:col-span-2')}>
          <div ref={canvasRef} className="relative min-h-0 flex-1">
          <ReactFlow
            nodes={shownNodes}
            edges={shownEdges}
            nodeTypes={nodeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            isValidConnection={isValidConnection}
            onReconnect={onReconnect}
            onReconnectStart={onReconnectStart}
            onReconnectEnd={onReconnectEnd}
            reconnectRadius={20}
            onNodeClick={(_, n) => {
              setSelected(n.id)
              setConfigOpen(true)
              closeMenu()
            }}
            onNodeContextMenu={openNodeMenu}
            onEdgeContextMenu={openEdgeMenu}
            onPaneClick={() => {
              setSelected(null)
              setConfigOpen(false)
              closeMenu()
            }}
            onPaneContextMenu={(e) => {
              e.preventDefault()
              closeMenu()
            }}
            onMoveStart={closeMenu}
            nodesDraggable={editable}
            nodesConnectable={editable}
            elementsSelectable
            deleteKeyCode={editable ? ['Delete', 'Backspace'] : null}
            colorMode={resolved}
            fitView
            fitViewOptions={{ padding: 0.2, maxZoom: 1 }}
            minZoom={0.2}
            snapToGrid
            snapGrid={[10, 10]}
            proOptions={{ hideAttribution: true }}
          >
            <Background variant={BackgroundVariant.Dots} gap={20} size={1.2} />
            <Controls showInteractive={false} />
            <MiniMap pannable zoomable style={{ width: 150, height: 100 }} className="!hidden md:!block" />
          </ReactFlow>
          {editable && (
            <div className="absolute top-2 left-2 lg:hidden">
              <select
                className="rounded-md border bg-background px-2 py-1 text-xs"
                value=""
                onChange={(e) => e.target.value && add(e.target.value)}
                aria-label={t('workflows.palette.add')}
              >
                <option value="">+ {t('workflows.palette.add')}</option>
                {/* native select: the palette is hidden on narrow screens */}
                {nodesForSelect(!!trigger, can).map((d) => (
                  <option key={d.type} value={d.type}>
                    {t(`workflows.nodes.${d.key}.label` as 'workflows.nodes.log.label')}
                  </option>
                ))}
              </select>
            </div>
          )}
          </div>
          <RunConsole
            detail={runId ? run : undefined}
            selectedNode={selected}
            selectedLabel={current?.name || current?.id || ''}
            open={consoleOpen}
            onOpenChange={setConsoleOpen}
            canStop={can('tasks.stop')}
            onStop={() => runId && actions.stopRun.mutate(runId)}
          />
        </Card>

        <Card className="min-h-0 gap-0 overflow-hidden rounded-2xl p-0 shadow-soft">
          <Tabs value={tab} onValueChange={(v) => setTab(v as 'runs' | 'data')} className="flex min-h-0 flex-1 flex-col gap-0">
            <div className="border-b p-2">
              <TabsList className="h-8 w-full">
                <TabsTrigger value="runs" className="text-xs">{t('workflows.tabs.runs')}</TabsTrigger>
                <TabsTrigger value="data" className="text-xs">{t('workflows.tabs.data')}</TabsTrigger>
              </TabsList>
            </div>
            <TabsContent value="runs" className="min-h-0 flex-1 overflow-y-auto p-3">
              <RunsPanel
                workflowId={workflow.id}
                selected={runId}
                onSelect={(id) => {
                  setRunId(id)
                  if (id) setConsoleOpen(true)
                }}
              />
            </TabsContent>
            <TabsContent value="data" className="min-h-0 flex-1 overflow-y-auto p-3">
              <RecordsPanel workflowId={workflow.id} name={body.name} active={tab === 'data'} />
            </TabsContent>
          </Tabs>
        </Card>
      </div>

      <Dialog open={!!current && configOpen} onOpenChange={setConfigOpen}>
        <DialogContent className="flex h-[min(90vh,820px)] w-full max-w-[min(96vw,1100px)] flex-col gap-0 overflow-hidden p-4 sm:max-w-[min(96vw,1100px)]">
          <DialogHeader className="sr-only">
            <DialogTitle>{current?.name || current?.id}</DialogTitle>
            <DialogDescription>{t('workflows.selectNode')}</DialogDescription>
          </DialogHeader>
          {current && (
            <fieldset disabled={!editable} className="flex min-h-0 flex-1 flex-col">
              <NodeConfig
                key={current.id}
                node={current}
                upstream={upstream}
                upstreamReports={reports}
                report={reports?.[current.id]}
                runId={runId}
                webhook={hook}
                connected={currentConnected}
                testPending={actions.run.isPending}
                onChange={(patch) => patchNode(current.id, patch)}
                onDelete={() => deleteNode(current.id)}
                onTest={can('workflows.run') ? () => void startRun({ until_node: current.id, repeat: 1 }) : undefined}
              />
            </fieldset>
          )}
        </DialogContent>
      </Dialog>

      {runOpen && (
        <RunDialog open={runOpen} onOpenChange={setRunOpen} trigger={trigger} saveFirst={dirty && editable} pending={actions.run.isPending} onRun={(o) => void startRun(o)} />
      )}

      {drag?.moved && (
        <div className="pointer-events-none fixed z-50 flex -translate-x-1/2 -translate-y-1/2 items-center gap-2 rounded-lg border bg-card px-2 py-1.5 text-xs font-medium shadow-lg" style={{ left: drag.x, top: drag.y }}>
          {(() => {
            const Icon = nodeDef(drag.type)?.icon ?? Play
            return <Icon className="size-3.5 text-primary" />
          })()}
          {t(`workflows.nodes.${nodeDef(drag.type)!.key}.label` as 'workflows.nodes.log.label')}
        </div>
      )}

      {menu && (
        <div className="fixed z-50 min-w-[180px] rounded-lg border bg-popover p-1 text-popover-foreground shadow-md" style={{ left: menu.x, top: menu.y }} role="menu">
            {menu.kind === 'node' ? (
              <>
                {!isTrigger(nodes.find((n) => n.id === menu.id)?.type ?? '') && (
                  <MenuItem icon={Copy} label={t('workflows.menu.duplicate')} onClick={() => (duplicateNode(menu.id), closeMenu())} />
                )}
                <MenuItem icon={Unlink} label={t('workflows.menu.disconnect')} onClick={() => (disconnectNode(menu.id), closeMenu())} />
                <div className="my-1 h-px bg-border" />
                <MenuItem icon={Trash2} label={t('workflows.menu.delete')} destructive onClick={() => (deleteNode(menu.id), closeMenu())} />
              </>
            ) : (
              <MenuItem icon={Scissors} label={t('workflows.menu.deleteEdge')} destructive onClick={() => (deleteEdge(menu.id), closeMenu())} />
            )}
        </div>
      )}
    </div>
  )
}

function MenuItem({ icon: Icon, label, onClick, destructive }: { icon: typeof Copy; label: string; onClick: () => void; destructive?: boolean }) {
  return (
    <button
      type="button"
      role="menuitem"
      onClick={onClick}
      className={cn(
        'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm outline-none hover:bg-accent focus-visible:bg-accent',
        destructive && 'text-destructive hover:bg-destructive/10',
      )}
    >
      <Icon className="size-4" /> {label}
    </button>
  )
}

const nodesForSelect = (hasTrigger: boolean, can: (p: string) => boolean) =>
  NODE_DEFS.filter((d) => !(d.category === 'trigger' && hasTrigger) && (!d.permission || can(d.permission)))

export function Editor({ workflow, onBack }: { workflow: Workflow; onBack: () => void }) {
  return (
    <ReactFlowProvider>
      <Canvas workflow={workflow} onBack={onBack} />
    </ReactFlowProvider>
  )
}
