import { useCallback, useEffect, useState } from 'react'

/** Fetch now and every `interval` ms; `data` is null until the first success, `error` tracks the last call. */
export function usePoll<T>(fetcher: () => Promise<T>, interval = 3000) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState(false)

  const refresh = useCallback(
    () =>
      fetcher()
        .then((d) => {
          setData(d)
          setError(false)
        })
        .catch(() => setError(true)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  )

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, interval)
    return () => clearInterval(id)
  }, [refresh, interval])

  return { data, error, refresh }
}
