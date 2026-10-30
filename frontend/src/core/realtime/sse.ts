export type SseMessage = { id?: string; event?: string; data: string }

/**
 * Incremental Server-Sent Events parser (spec subset: id / event / data / comments).
 * Used instead of EventSource because EventSource can't send an Authorization header.
 */
export function createSseParser(onMessage: (m: SseMessage) => void) {
  let buffer = ''
  let msg: { id?: string; event?: string; data: string[] } = { data: [] }

  const dispatch = () => {
    if (msg.data.length) onMessage({ id: msg.id, event: msg.event, data: msg.data.join('\n') })
    msg = { data: [] }
  }

  return (chunk: string) => {
    buffer += chunk
    const lines = buffer.split(/\r\n|\r|\n/)
    buffer = lines.pop() ?? '' // last piece may be incomplete
    for (const line of lines) {
      if (line === '') dispatch()
      else if (line.startsWith(':')) continue // comment / heartbeat
      else {
        const i = line.indexOf(':')
        const field = i === -1 ? line : line.slice(0, i)
        const value = i === -1 ? '' : line.slice(i + 1).replace(/^ /, '')
        if (field === 'data') msg.data.push(value)
        else if (field === 'id') msg.id = value
        else if (field === 'event') msg.event = value
      }
    }
  }
}
