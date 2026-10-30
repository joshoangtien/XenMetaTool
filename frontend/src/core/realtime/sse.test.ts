import { describe, expect, it } from 'vitest'
import { createSseParser, type SseMessage } from './sse'

function parseAll(...chunks: string[]) {
  const out: SseMessage[] = []
  const feed = createSseParser((m) => out.push(m))
  chunks.forEach(feed)
  return out
}

describe('createSseParser', () => {
  it('parses id + data and ignores comments / retry', () => {
    expect(parseAll('retry: 3000\n\n: ping\n\nid: 1\ndata: {"a":1}\n\n')).toEqual([{ id: '1', event: undefined, data: '{"a":1}' }])
  })

  it('handles messages split across chunks and CRLF', () => {
    expect(parseAll('da', 'ta: hel', 'lo\r\n', '\r\n')).toEqual([{ id: undefined, event: undefined, data: 'hello' }])
  })

  it('joins multi-line data', () => {
    expect(parseAll('event: x\ndata: a\ndata: b\n\n')[0]).toEqual({ id: undefined, event: 'x', data: 'a\nb' })
  })

  it('does not dispatch incomplete messages', () => {
    expect(parseAll('data: partial\n')).toEqual([])
  })
})
