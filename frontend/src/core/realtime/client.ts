import { apiFetch, onTokenChange } from '@/core/api'
import { createSseParser } from './sse'

export type RealtimeEvent<T = unknown> = { id: string; topic: string; data: T; ts: number; origin: string }
export type RealtimeStatus = 'connecting' | 'open' | 'closed'
type Handler = (e: RealtimeEvent) => void

const MIN_DELAY = 1_000
const MAX_DELAY = 30_000
// server pings every 15s; silence for longer means the connection is dead
const STALE_MS = 40_000

/**
 * One multiplexed SSE connection for the whole app (`GET /api/events`), with exponential-backoff reconnect.
 * Modules subscribe by topic prefix; on every (re)connect the server sends `system.hello`.
 */
export class RealtimeClient {
  private handlers = new Map<Handler, string>()
  private statusListeners = new Set<(s: RealtimeStatus) => void>()
  private controller: AbortController | null = null
  private retry = 0
  private timer: ReturnType<typeof setTimeout> | undefined
  private stopped = true
  private offToken: (() => void) | null = null
  status: RealtimeStatus = 'closed'

  start() {
    if (!this.stopped) return
    this.stopped = false
    this.offToken = onTokenChange(() => this.reconnect())
    void this.connect()
  }

  stop() {
    this.stopped = true
    this.offToken?.()
    clearTimeout(this.timer)
    this.controller?.abort()
    this.setStatus('closed')
  }

  subscribe(prefix: string, handler: Handler) {
    this.handlers.set(handler, prefix)
    return () => void this.handlers.delete(handler)
  }

  onStatus(cb: (s: RealtimeStatus) => void) {
    this.statusListeners.add(cb)
    return () => void this.statusListeners.delete(cb)
  }

  /** Visible for tests. */
  emit(event: RealtimeEvent) {
    for (const [handler, prefix] of this.handlers) {
      if (event.topic.startsWith(prefix)) {
        try {
          handler(event)
        } catch (err) {
          console.error('[realtime] handler failed', event.topic, err)
        }
      }
    }
  }

  private reconnect() {
    this.retry = 0
    this.controller?.abort()
  }

  private setStatus(s: RealtimeStatus) {
    if (s === this.status) return
    this.status = s
    this.statusListeners.forEach((cb) => cb(s))
  }

  private async connect() {
    if (this.stopped) return
    this.setStatus('connecting')
    const controller = new AbortController()
    this.controller = controller
    let watchdog: ReturnType<typeof setTimeout> | undefined
    const kick = () => {
      clearTimeout(watchdog)
      watchdog = setTimeout(() => controller.abort(), STALE_MS)
    }
    let authFailed = false

    try {
      const res = await apiFetch('/events', { signal: controller.signal, headers: { Accept: 'text/event-stream' } })
      if (res.status === 401) authFailed = true // apiFetch already tried to refresh
      if (!res.ok || !res.body) throw new Error(`events: HTTP ${res.status}`)
      this.retry = 0
      this.setStatus('open')
      kick()
      const parse = createSseParser((m) => {
        try {
          this.emit(JSON.parse(m.data) as RealtimeEvent)
        } catch {
          /* malformed event — ignore */
        }
      })
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
      for (;;) {
        const { value, done } = await reader.read()
        if (done) break
        kick()
        parse(value)
      }
    } catch {
      /* network error / abort → reconnect below */
    } finally {
      clearTimeout(watchdog)
    }

    if (this.stopped) return
    this.setStatus('closed')
    // unauthorized: wait for a new token (onTokenChange → reconnect) but still retry slowly
    const delay = authFailed ? MAX_DELAY : Math.min(MAX_DELAY, MIN_DELAY * 2 ** this.retry++)
    this.timer = setTimeout(() => void this.connect(), delay * (0.8 + Math.random() * 0.4))
  }
}
