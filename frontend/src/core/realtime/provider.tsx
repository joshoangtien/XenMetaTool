import { createContext, useContext, useEffect, useRef, useSyncExternalStore, type ReactNode } from 'react'
import { RealtimeClient, type RealtimeEvent, type RealtimeStatus } from './client'

const Ctx = createContext<RealtimeClient | null>(null)

export function RealtimeProvider({ client, children }: { client: RealtimeClient; children: ReactNode }) {
  useEffect(() => {
    client.start()
    return () => client.stop()
  }, [client])
  return <Ctx.Provider value={client}>{children}</Ctx.Provider>
}

function useClient() {
  const client = useContext(Ctx)
  if (!client) throw new Error('useRealtime* must be used inside RealtimeProvider')
  return client
}

export function useRealtimeStatus(): RealtimeStatus {
  const client = useClient()
  return useSyncExternalStore(
    (cb) => client.onStatus(cb),
    () => client.status,
  )
}

/** Run `handler` for every event whose topic starts with `prefix`. The handler may change between renders. */
export function useRealtimeEvent<T = unknown>(prefix: string, handler: (e: RealtimeEvent<T>) => void) {
  const client = useClient()
  const ref = useRef(handler)
  useEffect(() => {
    ref.current = handler
  })
  useEffect(() => client.subscribe(prefix, (e) => ref.current(e as RealtimeEvent<T>)), [client, prefix])
}

/** Polling interval to use while the realtime stream is down (false while it's healthy). */
export function useFallbackInterval(ms = 15_000): number | false {
  return useRealtimeStatus() === 'open' ? false : ms
}
