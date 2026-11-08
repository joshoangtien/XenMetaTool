import { describe, expect, it } from 'vitest'
import { appendLog, freeSpot, graphIssues, lineTone, repeatOf, newNodeId, outputsOf, parseImport, parseInput, pruneEdges, TEMPLATES, upstreamOf, webhookUrl, wouldCycle } from './lib'
import { NODE_DEFS } from './nodes'
import type { RunDetail, WfNode } from './types'

const n = (id: string, type: string, extra: Partial<WfNode> = {}): WfNode => ({ id, type, name: '', params: {}, position: { x: 0, y: 0 }, ...extra })

describe('workflow graph helpers', () => {
  it('gives short, unused node ids', () => {
    expect(newNodeId('http.request', [])).toBe('http_1')
    expect(newNodeId('http.request', [{ id: 'http_1' }, { id: 'http_3' }])).toBe('http_2')
    expect(newNodeId('mail.wait', [])).toBe('mail_wait_1')
  })

  it('adds the error output only when failures branch', () => {
    expect(outputsOf(n('a', 'flow.if'))).toEqual(['true', 'false'])
    expect(outputsOf(n('a', 'http.request', { onError: 'branch' }))).toEqual(['main', 'error'])
    expect(outputsOf(n('a', 'trigger.manual', { onError: 'branch' }))).toEqual(['main'])
    expect(outputsOf(n('a', 'flow.stop'))).toEqual([])
  })

  it('detects connections that would close a cycle', () => {
    const edges = [
      { source: 'a', target: 'b' },
      { source: 'b', target: 'c' },
    ]
    expect(wouldCycle(edges, 'c', 'a')).toBe(true)
    expect(wouldCycle(edges, 'a', 'c')).toBe(false)
    expect(wouldCycle(edges, 'a', 'a')).toBe(true)
  })

  it('lists upstream nodes, closest first', () => {
    const edges = [
      { source: 't', target: 'a' },
      { source: 'a', target: 'b' },
      { source: 't', target: 'b' },
    ]
    expect(upstreamOf('b', edges)).toEqual(['a', 't'])
  })

  it('reports trigger problems', () => {
    expect(graphIssues([n('a', 'log')])).toEqual(['noTrigger'])
    expect(graphIssues([n('a', 'trigger.manual'), n('b', 'trigger.webhook')])).toEqual(['manyTriggers'])
    expect(graphIssues([n('a', 'trigger.manual'), n('b', 'nope')])).toEqual(['unknownType'])
  })

  it('drops edges whose handle or node is gone', () => {
    const nodes = [n('a', 'http.request', { onError: 'stop' }), n('b', 'log')]
    const edges = [
      { id: '1', source: 'a', target: 'b', sourceHandle: 'main' },
      { id: '2', source: 'a', target: 'b', sourceHandle: 'error' },
      { id: '3', source: 'a', target: 'gone', sourceHandle: 'main' },
    ]
    expect(pruneEdges(nodes, edges).map((e) => e.id)).toEqual(['1'])
  })

  it('parses run input and imports', () => {
    expect(parseInput('')).toEqual({})
    expect(parseInput('{"a": 1}')).toEqual({ a: 1 })
    expect(parseInput('plain')).toBe('plain')
    expect(parseImport('{"nodes": [], "edges": []}', 'file')).toMatchObject({ name: 'file', enabled: false })
    expect(parseImport('{"nodes": []}', 'file')).toBeNull()
    expect(parseImport('not json', 'file')).toBeNull()
  })

  it('places new nodes where nothing else is', () => {
    const at = (x: number, y: number) => ({ position: { x, y } })
    expect(freeSpot({ x: 0, y: 0 }, [])).toEqual({ x: 0, y: 0 })
    expect(freeSpot({ x: 280, y: 0 }, [at(280, 0), at(280, 100)])).toEqual({ x: 280, y: 200 })
  })

  it('builds the webhook URL', () => {
    expect(webhookUrl('http://127.0.0.1:18600/', 'k-1')).toBe('http://127.0.0.1:18600/api/workflows/hooks/k-1')
  })

  it('templates only use known node types and valid handles', () => {
    const types = new Set(NODE_DEFS.map((d) => d.type))
    for (const tpl of TEMPLATES) {
      expect(graphIssues(tpl.body.nodes)).toEqual([])
      for (const node of tpl.body.nodes) expect(types.has(node.type)).toBe(true)
      expect(pruneEdges(tpl.body.nodes, tpl.body.edges)).toHaveLength(tpl.body.edges.length)
    }
  })

  it('merges live log lines into the run view, once each, in order', () => {
    const base: RunDetail = { run: {} as RunDetail['run'], nodes: {}, logs: [{ seq: 1, line: 'a' }], iteration: 1, repeat: 1 }
    const ev = (seq: number, line: string, node_id: string | null = null) => ({ workflow_id: 'w', run_id: 'r', node_id, seq, line })
    let d = appendLog(base, ev(3, '▶ http_1', 'http_1'))
    d = appendLog(d, ev(2, 'b'))
    d = appendLog(d, ev(3, '▶ http_1', 'http_1'))
    expect(d.logs.map((l) => l.seq)).toEqual([1, 2, 3])
    expect(d.nodes.http_1.logs).toEqual([{ seq: 3, line: '▶ http_1' }])
  })

  it('colours log lines by kind', () => {
    expect(lineTone('ERROR: ✗ a')).toBe('error')
    expect(lineTone('✓ a (3ms)')).toBe('ok')
    expect(lineTone('▶ a')).toBe('start')
    expect(lineTone('── Pass 2/3 ──')).toBe('pass')
    expect(lineTone('[a] hi')).toBe('plain')
  })

  it('reads repeat settings from the trigger', () => {
    expect(repeatOf(undefined)).toEqual({ repeat: 1, interval: 0, continue_on_error: false })
    expect(repeatOf(n('t', 'trigger.manual', { params: { repeat: 0, interval: 5, continue_on_error: true } }))).toEqual({ repeat: 0, interval: 5, continue_on_error: true })
    expect(repeatOf(n('t', 'trigger.manual', { params: { repeat: '{{ x }}' } })).repeat).toBe(1)
  })
})
