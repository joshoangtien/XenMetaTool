import { apiFetch } from './client'

export type WaitOptions = { timeoutMs?: number; signal?: AbortSignal }

/**
 * Resolve once the backend answers /api/health. On desktop the shell starts the backend at the same
 * time as the window, and in dev it may be restarting — so the UI must wait instead of failing.
 * Polls with backoff (250ms → 2s). → false on timeout/abort.
 */
export async function waitForBackend({ timeoutMs = 60_000, signal }: WaitOptions = {}): Promise<boolean> {
  const deadline = Date.now() + timeoutMs
  let delay = 250
  while (!signal?.aborted && Date.now() < deadline) {
    try {
      const res = await apiFetch('/health', { timeoutMs: 2_000, retryAuth: false, signal })
      if (res.ok) return true
    } catch {
      /* connection refused / timeout — not up yet */
    }
    await new Promise((r) => setTimeout(r, delay))
    delay = Math.min(delay * 2, 2_000)
  }
  return false
}
