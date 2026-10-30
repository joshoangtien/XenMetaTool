import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { describeError } from '@/core/i18n/errors'
import { copyText } from '@/core/platform'
import { useFallbackInterval, useRealtimeEvent } from '@/core/realtime'
import { accountKeys, accountsApi } from './api'
import type { Account } from './types'

export function useAccounts(platform: string) {
  const interval = useFallbackInterval(30_000)
  return useQuery({ queryKey: accountKeys.list(platform), queryFn: () => accountsApi.list(platform), refetchInterval: interval })
}

export function useAccountCounts() {
  const interval = useFallbackInterval(30_000)
  return useQuery({ queryKey: accountKeys.counts(), queryFn: accountsApi.counts, refetchInterval: interval })
}

/** Row actions. Each patches the cache optimistically from the server response; realtime tells other clients. */
export function useAccountActions() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const fail = (e: unknown) => toast.error(t('common.error'), { description: describeError(e) })
  const patch = (a: Account) =>
    qc.setQueriesData<Account[]>({ queryKey: [...accountKeys.all, 'list'] }, (list) => list?.map((x) => (x.id === a.id ? a : x)))

  const sync = useMutation({
    mutationFn: accountsApi.sync,
    onSuccess: (a) => {
      patch(a)
      toast.success(t('accounts.synced'))
    },
    onError: fail,
  })

  const logout = useMutation({
    mutationFn: accountsApi.logout,
    onSuccess: (a) => {
      patch(a)
      toast(t('accounts.loggedOut'))
    },
    onError: fail,
  })

  const remove = useMutation({
    mutationFn: accountsApi.remove,
    onSuccess: ({ deleted }) => {
      toast.success(t('accounts.deleted', { count: deleted }))
      return qc.invalidateQueries({ queryKey: accountKeys.all })
    },
    onError: fail,
  })

  const copyPassword = async (id: string) => {
    try {
      // fetched on demand, never cached
      const { password } = await accountsApi.password(id)
      await copyText(password)
      toast.success(t('accounts.copied'))
      return true
    } catch (e) {
      fail(e)
      return false
    }
  }

  return { sync, logout, remove, copyPassword }
}

/** Mounted once by the shell: any change (this or another client/instance) refreshes account data. */
export function useAccountsRealtime() {
  const qc = useQueryClient()
  useRealtimeEvent('accounts.changed', () => void qc.invalidateQueries({ queryKey: accountKeys.all }))
}
