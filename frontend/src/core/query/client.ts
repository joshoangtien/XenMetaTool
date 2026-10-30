import { QueryClient } from '@tanstack/react-query'
import { ApiError } from '@/core/api'

/** Server-state cache. Realtime events keep it fresh, so polling is only a fallback when the stream is down. */
export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        gcTime: 5 * 60_000,
        refetchOnWindowFocus: false,
        // retry network/5xx once; a 4xx won't fix itself
        retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 1,
      },
      mutations: { retry: false },
    },
  })
}
