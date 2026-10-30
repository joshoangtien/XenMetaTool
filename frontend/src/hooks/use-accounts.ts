import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { api, type Account } from '@/lib/api'
import { copyText } from '@/lib/clipboard'

export type Counts = Record<string, number>

export function useAccounts(platform: string) {
  const { t } = useTranslation()
  const [accounts, setAccounts] = useState<Account[] | null>(null)
  const [counts, setCounts] = useState<Counts>({})
  const [error, setError] = useState(false)

  const refresh = useCallback(async () => {
    try {
      const q = platform === 'all' ? '' : `?platform=${platform}`
      const [list, c] = await Promise.all([api<Account[]>(`/accounts${q}`), api<Counts>('/accounts/counts')])
      setAccounts(list)
      setCounts(c)
      setError(false)
    } catch {
      setError(true)
    }
  }, [platform])

  useEffect(() => {
    setAccounts(null)
    refresh()
    const id = setInterval(refresh, 10_000)
    return () => clearInterval(id)
  }, [refresh])

  const patch = (a: Account) => setAccounts((list) => list?.map((x) => (x.id === a.id ? a : x)) ?? null)

  const fail = (e: unknown) => toast.error(t('common.error'), { description: String(e) })

  const sync = useCallback(async (id: string) => {
    try {
      patch(await api<Account>(`/accounts/${id}/sync`, { method: 'POST' }))
      toast.success(t('accounts.synced'))
    } catch (e) {
      fail(e)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t])

  const logout = useCallback(async (id: string) => {
    try {
      patch(await api<Account>(`/accounts/${id}/logout`, { method: 'POST' }))
      toast(t('accounts.loggedOut'))
    } catch (e) {
      fail(e)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t])

  const remove = useCallback(
    async (ids: string[]) => {
      try {
        const { deleted } = await api<{ deleted: number }>('/accounts/delete', { method: 'POST', body: JSON.stringify({ ids }) })
        toast.success(t('accounts.deleted', { count: deleted }))
        await refresh()
      } catch (e) {
        fail(e)
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [t, refresh],
  )

  const copyPassword = useCallback(async (id: string) => {
    try {
      const { password } = await api<{ password: string }>(`/accounts/${id}/password`)
      await copyText(password)
      toast.success(t('accounts.copied'))
      return true
    } catch (e) {
      fail(e)
      return false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t])

  return { accounts: accounts ?? [], loading: accounts === null && !error, error, counts, refresh, sync, logout, remove, copyPassword }
}
