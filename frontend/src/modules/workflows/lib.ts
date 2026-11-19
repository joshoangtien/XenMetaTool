import { isTrigger, nodeDef } from './nodes'
import type { LogEvent, LogLine, RunDetail, WfEdge, WfNode, WorkflowBody } from './types'

/** `http_1`, `http_2`, … — short and stable, since `{{ nodes.<id> }}` placeholders refer to it. */
export function newNodeId(type: string, existing: readonly { id: string }[]): string {
  const prefix = nodeDef(type)?.key.replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`) ?? 'node'
  const taken = new Set(existing.map((n) => n.id))
  let i = 1
  while (taken.has(`${prefix}_${i}`)) i++
  return `${prefix}_${i}`
}

export function newNode(type: string, name: string, existing: readonly WfNode[], position: { x: number; y: number }): WfNode {
  const def = nodeDef(type)
  return { id: newNodeId(type, existing), type, name, params: structuredClone(def?.defaults ?? {}), position, onError: 'stop' }
}

/** Nearest spot below `pos` that doesn't overlap another node (nodes are ~210×56). */
export function freeSpot(pos: { x: number; y: number }, nodes: readonly { position: { x: number; y: number } }[]) {
  const spot = { ...pos }
  while (nodes.some((n) => Math.abs(n.position.x - spot.x) < 220 && Math.abs(n.position.y - spot.y) < 80)) spot.y += 100
  return spot
}

/** Output handles of a node, with `error` when failures are routed to their own branch. */
export function outputsOf(node: Pick<WfNode, 'type' | 'onError'>): string[] {
  const outs = [...(nodeDef(node.type)?.outputs ?? ['main'])]
  if (node.onError === 'branch' && !isTrigger(node.type)) outs.push('error')
  return outs
}

/** Would connecting source → target close a loop? (The backend refuses cycles; repeating uses a Loop node.) */
export function wouldCycle(edges: readonly Pick<WfEdge, 'source' | 'target'>[], source: string, target: string): boolean {
  if (source === target) return true
  const next = new Map<string, string[]>()
  for (const e of edges) next.set(e.source, [...(next.get(e.source) ?? []), e.target])
  const seen = new Set<string>()
  const stack = [target]
  while (stack.length) {
    const n = stack.pop()!
    if (n === source) return true
    if (seen.has(n)) continue
    seen.add(n)
    stack.push(...(next.get(n) ?? []))
  }
  return false
}

export type Issue = 'noTrigger' | 'manyTriggers' | 'unknownType'

export function graphIssues(nodes: readonly WfNode[]): Issue[] {
  const issues: Issue[] = []
  const triggers = nodes.filter((n) => isTrigger(n.type)).length
  if (triggers === 0) issues.push('noTrigger')
  if (triggers > 1) issues.push('manyTriggers')
  if (nodes.some((n) => !nodeDef(n.type))) issues.push('unknownType')
  return issues
}

/** Flatten a JSON value into clickable `{{ … }}` paths (cap depth/count for the picker). */
export function valuePaths(
  value: unknown,
  root: string,
  opts: { maxDepth?: number; maxPaths?: number } = {},
): { path: string; preview: string }[] {
  const maxDepth = opts.maxDepth ?? 6
  const maxPaths = opts.maxPaths ?? 80
  const out: { path: string; preview: string }[] = []

  const previewOf = (v: unknown): string => {
    if (v === null || v === undefined) return String(v)
    if (typeof v === 'string') return v.length > 40 ? `${v.slice(0, 40)}…` : v
    if (typeof v === 'number' || typeof v === 'boolean') return String(v)
    if (Array.isArray(v)) return `[${v.length}]`
    if (typeof v === 'object') return `{${Object.keys(v as object).length}}`
    return String(v)
  }

  const walk = (v: unknown, path: string, depth: number) => {
    if (out.length >= maxPaths) return
    out.push({ path, preview: previewOf(v) })
    if (depth >= maxDepth || v === null || v === undefined) return
    if (Array.isArray(v)) {
      const n = Math.min(v.length, 20)
      for (let i = 0; i < n; i++) walk(v[i], `${path}[${i}]`, depth + 1)
      return
    }
    if (typeof v === 'object') {
      for (const [k, child] of Object.entries(v as Record<string, unknown>)) {
        if (out.length >= maxPaths) return
        const seg = /^[A-Za-z_][A-Za-z0-9_]*$/.test(k) ? `.${k}` : `[${JSON.stringify(k)}]`
        walk(child, `${path}${seg}`, depth + 1)
      }
    }
  }

  walk(value, root, 0)
  return out
}

/** Whether `target` can be reached from `from` following edges forward. */
export function reachableFrom(from: string, target: string, edges: readonly Pick<WfEdge, 'source' | 'target'>[]): boolean {
  if (from === target) return true
  const next = new Map<string, string[]>()
  for (const e of edges) next.set(e.source, [...(next.get(e.source) ?? []), e.target])
  const seen = new Set<string>()
  const stack = [from]
  while (stack.length) {
    const n = stack.pop()!
    if (seen.has(n)) continue
    seen.add(n)
    for (const t of next.get(n) ?? []) {
      if (t === target) return true
      stack.push(t)
    }
  }
  return false
}

/** Nodes that run before `id`: what its placeholders can refer to. Closest first. */
export function upstreamOf(id: string, edges: readonly Pick<WfEdge, 'source' | 'target'>[]): string[] {
  const prev = new Map<string, string[]>()
  for (const e of edges) prev.set(e.target, [...(prev.get(e.target) ?? []), e.source])
  const order: string[] = []
  const queue = [...(prev.get(id) ?? [])]
  while (queue.length) {
    const n = queue.shift()!
    if (order.includes(n) || n === id) continue
    order.push(n)
    queue.push(...(prev.get(n) ?? []))
  }
  return order
}

/** Drop edges whose handle no longer exists (e.g. error branch switched off) or whose node was deleted. */
export function pruneEdges(nodes: readonly WfNode[], edges: readonly WfEdge[]): WfEdge[] {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  return edges.filter((e) => {
    const source = byId.get(e.source)
    return source && byId.has(e.target) && outputsOf(source).includes(e.sourceHandle || 'main')
  })
}

const insert = (lines: readonly LogLine[], line: LogLine): LogLine[] => {
  if (lines.some((l) => l.seq === line.seq)) return lines as LogLine[]
  const next = [...lines, line]
  return next[next.length - 2]?.seq > line.seq ? next.sort((a, b) => a.seq - b.seq) : next
}

/** A live log line into the cached run view: the run's log and, for a step's line, that step's own. */
export function appendLog(detail: RunDetail, e: LogEvent): RunDetail {
  const line = { seq: e.seq, line: e.line }
  const logs = insert(detail.logs, line)
  if (!e.node_id) return logs === detail.logs ? detail : { ...detail, logs }
  const node = detail.nodes[e.node_id] ?? { status: 'running' as const, runs: 1 }
  return { ...detail, logs, nodes: { ...detail.nodes, [e.node_id]: { ...node, logs: insert(node.logs ?? [], line) } } }
}

export type LineTone = 'error' | 'ok' | 'start' | 'pass' | 'plain'

export const TONE_CLASS: Record<LineTone, string> = {
  error: 'text-destructive',
  ok: 'text-success',
  start: 'text-muted-foreground',
  pass: 'font-semibold text-primary',
  plain: 'text-foreground/85',
}

export function lineTone(line: string): LineTone {
  if (line.startsWith('ERROR') || line.startsWith('✗')) return 'error'
  if (line.startsWith('✓')) return 'ok'
  if (line.startsWith('▶')) return 'start'
  if (line.startsWith('──')) return 'pass'
  return 'plain'
}

/** Repeat settings a trigger node carries (the Run dialog starts from them). */
export function repeatOf(trigger: WfNode | undefined) {
  const p = trigger?.params ?? {}
  const repeat = Number(p.repeat ?? 1)
  return {
    repeat: Number.isFinite(repeat) && repeat >= 0 ? Math.floor(repeat) : 1,
    interval: Number(p.interval ?? 0) || 0,
    continue_on_error: p.continue_on_error === true,
  }
}

export const webhookUrl = (base: string, key: string) => `${base.replace(/\/$/, '')}/api/workflows/hooks/${encodeURIComponent(key)}`

/** Parse what the user typed as run input: JSON if it parses, else the text itself. */
export function parseInput(text: string): unknown {
  const trimmed = text.trim()
  if (!trimmed) return {}
  try {
    return JSON.parse(trimmed)
  } catch {
    return trimmed
  }
}

/** A file from "Export" (or any object with nodes/edges) → body for a new workflow. */
export function parseImport(text: string, fallbackName: string): WorkflowBody | null {
  let data: unknown
  try {
    data = JSON.parse(text)
  } catch {
    return null
  }
  if (!data || typeof data !== 'object') return null
  const d = data as Partial<WorkflowBody>
  if (!Array.isArray(d.nodes) || !Array.isArray(d.edges)) return null
  return {
    name: typeof d.name === 'string' && d.name.trim() ? d.name.trim().slice(0, 200) : fallbackName,
    description: typeof d.description === 'string' ? d.description.slice(0, 2000) : '',
    nodes: d.nodes,
    edges: d.edges,
    enabled: false,
  }
}

export const exportable = (w: WorkflowBody) => ({ name: w.name, description: w.description, nodes: w.nodes, edges: w.edges })

// ---- starter templates ----

type Template = { key: 'blank' | 'formLoop' | 'http' | 'schedule' | 'webhook'; body: Omit<WorkflowBody, 'name' | 'enabled'> }

const at = (x: number, y = 0) => ({ x, y })

export const TEMPLATES: readonly Template[] = [
  {
    key: 'blank',
    body: { description: '', nodes: [{ id: 'manual_1', type: 'trigger.manual', name: '', params: {}, position: at(0), onError: 'stop' }], edges: [] },
  },
  {
    // the classic sign-up loop: random data → page → form → wait → confirm → success saved / failure reported, again and again
    key: 'formLoop',
    body: {
      description: '',
      nodes: [
        { id: 'manual_1', type: 'trigger.manual', name: '', params: { repeat: 5, interval: 2, continue_on_error: true }, position: at(0), onError: 'stop' },
        {
          id: 'random_1',
          type: 'data.random',
          name: '',
          params: {
            fields: [
              { key: 'email', kind: 'email', option: 'example.com' },
              { key: 'name', kind: 'name', option: '' },
              { key: 'phone', kind: 'phone', option: '' },
              { key: 'password', kind: 'password', option: '14' },
            ],
          },
          position: at(260),
          onError: 'stop',
        },
        { id: 'browser_open_1', type: 'browser.open', name: '', params: { ...nodeDef('browser.open')!.defaults }, position: at(520), onError: 'stop' },
        { id: 'browser_goto_1', type: 'browser.goto', name: '', params: { url: 'https://example.com/', wait_until: 'load', timeout: 30 }, position: at(780), onError: 'stop' },
        { id: 'browser_click_1', type: 'browser.click', name: '', params: { selector: '#start', button: 'left', double: false, timeout: 30 }, position: at(1040), onError: 'stop' },
        { id: 'browser_wait_1', type: 'browser.wait', name: '', params: { selector: 'form', state: 'visible', timeout: 30 }, position: at(1300), onError: 'stop' },
        {
          id: 'browser_fill_1',
          type: 'browser.fill',
          name: '',
          params: {
            fields: [
              { key: '#email', value: '{{ nodes.random_1.email }}' },
              { key: '#name', value: '{{ nodes.random_1.name }}' },
              { key: '#phone', value: '{{ nodes.random_1.phone }}' },
              { key: '#password', value: '{{ nodes.random_1.password }}' },
            ],
            submit: 'button[type=submit]',
            delay_ms: 0,
            timeout: 30,
          },
          position: at(1560),
          onError: 'stop',
        },
        { id: 'browser_click_2', type: 'browser.click', name: '', params: { selector: '#confirm', button: 'left', double: false, timeout: 60 }, position: at(1820), onError: 'stop' },
        { id: 'browser_check_1', type: 'browser.check', name: '', params: { success: '.alert-success', failure: '.alert-danger', timeout: 60 }, position: at(2080), onError: 'branch' },
        {
          id: 'save_1',
          type: 'data.save',
          name: '',
          params: {
            fields: [
              { key: 'email', value: '{{ nodes.random_1.email }}' },
              { key: 'name', value: '{{ nodes.random_1.name }}' },
              { key: 'phone', value: '{{ nodes.random_1.phone }}' },
              { key: 'password', value: '{{ nodes.random_1.password }}' },
              { key: 'message', value: '{{ nodes.browser_check_1.text }}' },
            ],
          },
          position: at(2360, -100),
          onError: 'stop',
        },
        { id: 'browser_close_1', type: 'browser.close', name: '', params: {}, position: at(2640, -100), onError: 'stop' },
        { id: 'browser_close_2', type: 'browser.close', name: '', params: {}, position: at(2360, 100), onError: 'stop' },
        {
          id: 'notify_1',
          type: 'notify',
          name: '',
          params: { title: '✗ {{ nodes.random_1.email }}', message: '{{ nodes.browser_check_1.text }}{{ nodes.browser_check_1.error }}', level: 'error' },
          position: at(2640, 100),
          onError: 'stop',
        },
      ],
      edges: [
        { id: 'e1', source: 'manual_1', target: 'random_1', sourceHandle: 'main' },
        { id: 'e2', source: 'random_1', target: 'browser_open_1', sourceHandle: 'main' },
        { id: 'e3', source: 'browser_open_1', target: 'browser_goto_1', sourceHandle: 'main' },
        { id: 'e4', source: 'browser_goto_1', target: 'browser_click_1', sourceHandle: 'main' },
        { id: 'e5', source: 'browser_click_1', target: 'browser_wait_1', sourceHandle: 'main' },
        { id: 'e6', source: 'browser_wait_1', target: 'browser_fill_1', sourceHandle: 'main' },
        { id: 'e7', source: 'browser_fill_1', target: 'browser_click_2', sourceHandle: 'main' },
        { id: 'e8', source: 'browser_click_2', target: 'browser_check_1', sourceHandle: 'main' },
        { id: 'e9', source: 'browser_check_1', target: 'save_1', sourceHandle: 'success' },
        { id: 'e10', source: 'save_1', target: 'browser_close_1', sourceHandle: 'main' },
        { id: 'e11', source: 'browser_check_1', target: 'browser_close_2', sourceHandle: 'failure' },
        { id: 'e12', source: 'browser_check_1', target: 'browser_close_2', sourceHandle: 'error' },
        { id: 'e13', source: 'browser_close_2', target: 'notify_1', sourceHandle: 'main' },
      ],
    },
  },
  {
    key: 'http',
    body: {
      description: '',
      nodes: [
        { id: 'manual_1', type: 'trigger.manual', name: '', params: {}, position: at(0), onError: 'stop' },
        {
          id: 'http_1',
          type: 'http.request',
          name: '',
          params: { ...nodeDef('http.request')!.defaults, url: 'https://httpbin.org/json' },
          position: at(280),
          onError: 'stop',
        },
        { id: 'if_1', type: 'flow.if', name: '', params: { left: '{{ nodes.http_1.status }}', operator: 'equals', right: '200' }, position: at(560), onError: 'stop' },
        { id: 'log_1', type: 'log', name: '', params: { message: '{{ nodes.http_1.body }}' }, position: at(840, -90), onError: 'stop' },
        { id: 'notify_1', type: 'notify', name: '', params: { title: 'HTTP {{ nodes.http_1.status }}', message: '', level: 'error' }, position: at(840, 90), onError: 'stop' },
      ],
      edges: [
        { id: 'e1', source: 'manual_1', target: 'http_1', sourceHandle: 'main' },
        { id: 'e2', source: 'http_1', target: 'if_1', sourceHandle: 'main' },
        { id: 'e3', source: 'if_1', target: 'log_1', sourceHandle: 'true' },
        { id: 'e4', source: 'if_1', target: 'notify_1', sourceHandle: 'false' },
      ],
    },
  },
  {
    key: 'schedule',
    body: {
      description: '',
      nodes: [
        { id: 'schedule_1', type: 'trigger.schedule', name: '', params: { minutes: 60 }, position: at(0), onError: 'stop' },
        { id: 'accounts_1', type: 'accounts.action', name: '', params: { ...nodeDef('accounts.action')!.defaults, validity: 'valid' }, position: at(280), onError: 'stop' },
        { id: 'if_1', type: 'flow.if', name: '', params: { left: '{{ nodes.accounts_1.failed }}', operator: 'gt', right: '0' }, position: at(560), onError: 'stop' },
        {
          id: 'notify_1',
          type: 'notify',
          name: '',
          params: { title: '{{ nodes.accounts_1.failed }}/{{ nodes.accounts_1.total }}', message: '', level: 'warning' },
          position: at(840),
          onError: 'stop',
        },
      ],
      edges: [
        { id: 'e1', source: 'schedule_1', target: 'accounts_1', sourceHandle: 'main' },
        { id: 'e2', source: 'accounts_1', target: 'if_1', sourceHandle: 'main' },
        { id: 'e3', source: 'if_1', target: 'notify_1', sourceHandle: 'true' },
      ],
    },
  },
  {
    key: 'webhook',
    body: {
      description: '',
      nodes: [
        { id: 'webhook_1', type: 'trigger.webhook', name: '', params: {}, position: at(0), onError: 'stop' },
        { id: 'loop_1', type: 'flow.loop', name: '', params: { items: '{{ trigger.body.items }}' }, position: at(280), onError: 'stop' },
        { id: 'log_1', type: 'log', name: '', params: { message: '#{{ index }}: {{ item }}' }, position: at(560, -80), onError: 'stop' },
        { id: 'notify_1', type: 'notify', name: '', params: { title: 'Webhook', message: '{{ nodes.loop_1.count }}', level: 'success' }, position: at(560, 80), onError: 'stop' },
      ],
      edges: [
        { id: 'e1', source: 'webhook_1', target: 'loop_1', sourceHandle: 'main' },
        { id: 'e2', source: 'loop_1', target: 'log_1', sourceHandle: 'item' },
        { id: 'e3', source: 'loop_1', target: 'notify_1', sourceHandle: 'done' },
      ],
    },
  },
]
