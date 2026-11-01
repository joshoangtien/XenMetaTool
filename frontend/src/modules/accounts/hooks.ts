import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { ApiError } from '@/core/api'
import { describeError } from '@/core/i18n/errors'
import { copyText, deleteAccountProfiles, isTauri, openAccountProfile, saveFile } from '@/core/platform'
import { useFallbackInterval, useRealtimeEvent } from '@/core/realtime'
import { accountKeys, accountsApi } from './api'
import { exportFileName } from './lib'
import type { Account, ExportBody } from './types'

export function useAccounts(platform: string) {
  const interval = useFallbackInterval(30_000)
  return useQuery({ queryKey: accountKeys.list(platform), queryFn: () => accountsApi.list(platform), refetchInterval: interval })
}

export function useAccountCounts() {
  const interval = useFallbackInterval(30_000)
  return useQuery({ queryKey: accountKeys.counts(), queryFn: accountsApi.counts, refetchInterval: interval })
}

export function usePlatforms() {
  return useQuery({ queryKey: accountKeys.platforms(), queryFn: accountsApi.platforms, staleTime: 5 * 60_000 })
}

export function useCatalog() {
  return useQuery({ queryKey: accountKeys.catalog(), queryFn: accountsApi.catalog, staleTime: 5 * 60_000 })
}

/** Row actions. Each patches the cache optimistically from the server response; realtime tells other clients. */
export function useAccountActions() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const fail = (e: unknown) => toast.error(t('common.error'), { description: describeError(e) })
  const patch = (a: Account) =>
    qc.setQueriesData<Account[]>({ queryKey: [...accountKeys.all, 'list'] }, (list) => list?.map((x) => (x.id === a.id ? a : x)))

  const create = useMutation({
    mutationFn: accountsApi.create,
    onSuccess: () => {
      toast.success(t('accounts.added'))
      return qc.invalidateQueries({ queryKey: accountKeys.all })
    },
    onError: fail,
  })

  const runAction = useMutation({
    mutationFn: accountsApi.runAction,
    onSuccess: ({ account, message }) => {
      patch(account)
      toast.success(message || t('accounts.actionDone'))
    },
    onError: (e) => {
      if (e instanceof ApiError && e.code === 'account_busy') {
        toast.error(t('accounts.busy'))
        return
      }
      // the plugin's own message says what went wrong; the generic text for a 502 wouldn't
      const detail = e instanceof ApiError && e.code === 'platform_action_failed' && typeof e.detail === 'string' ? e.detail : describeError(e)
      toast.error(t('common.error'), { description: detail })
    },
  })

  const bulkAction = useMutation({
    mutationFn: accountsApi.bulkAction,
    onSuccess: ({ tasks, skipped }) => toast.success(t('accounts.bulkStarted', { tasks: tasks.length, skipped })),
    onError: fail,
  })

  const patchAccount = useMutation({
    mutationFn: accountsApi.patch,
    onSuccess: patch,
    onError: fail,
  })

  const bulkUpdate = useMutation({
    mutationFn: accountsApi.bulkUpdate,
    onSuccess: ({ updated }) => {
      toast.success(t('accounts.track.updated', { count: updated }))
      return qc.invalidateQueries({ queryKey: accountKeys.all })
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
    onSuccess: ({ deleted }, ids) => {
      toast.success(t('accounts.deleted', { count: deleted }))
      if (isTauri) void deleteAccountProfiles(ids).catch(() => {})
      return qc.invalidateQueries({ queryKey: accountKeys.all })
    },
    onError: fail,
  })

  const copyPassword = async (id: string) => {
    try {
      // fetched on demand, never cached
      const { value } = await accountsApi.credential(id, 'password')
      await copyText(value)
      toast.success(t('accounts.copied'))
      return true
    } catch (e) {
      fail(e)
      return false
    }
  }

  const copyTotp = async (id: string) => {
    try {
      const { code, remaining } = await accountsApi.totp(id)
      // the clipboard can refuse; the code is still what the user came for
      const copied = await copyText(code).then(
        () => true,
        () => false,
      )
      toast[copied ? 'success' : 'info'](t(copied ? 'accounts.track.totpCopied' : 'accounts.track.totpShown', { code, remaining }))
    } catch (e) {
      fail(e)
    }
  }

  const openProfile = async (id: string, url: string) => {
    try {
      await openAccountProfile(id, url)
    } catch (e) {
      toast.error(t('common.error'), { description: e === 'chrome_not_found' ? t('accounts.track.noChrome') : String(e) })
    }
  }

  return { create, runAction, bulkAction, patchAccount, bulkUpdate, logout, remove, copyPassword, copyTotp, openProfile }
}

/** Import and export. The file's content stays in the dialog, never in the query cache. */
export function useAccountTransfer() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const fail = (e: unknown) => {
    const detail = e instanceof ApiError && e.code === 'invalid_import_file' ? t('accounts.transfer.badFile') : describeError(e)
    toast.error(t('common.error'), { description: detail })
  }

  const exportFile = useMutation({
    mutationFn: async (body: ExportBody) => saveFile(await accountsApi.export(body), exportFileName(body.format, body.include_secrets)),
    onSuccess: () => toast.success(t('accounts.transfer.exported')),
    onError: fail,
  })

  const preview = useMutation({ mutationFn: accountsApi.previewImport, onError: fail })

  const importFile = useMutation({
    mutationFn: accountsApi.import,
    onSuccess: (r) => {
      toast.success(t('accounts.transfer.imported', r))
      return qc.invalidateQueries({ queryKey: accountKeys.all })
    },
    onError: fail,
  })

  return { exportFile, preview, importFile }
}

/** Mounted once by the shell: any change (this or another client/instance) refreshes account data. */
export function useAccountsRealtime() {
  const qc = useQueryClient()
  useRealtimeEvent('accounts.changed', () => void qc.invalidateQueries({ queryKey: accountKeys.all }))
  // an admin edited the catalog: forms and tabs follow at once
  useRealtimeEvent('accounts.catalog', () => {
    void qc.invalidateQueries({ queryKey: accountKeys.platforms() })
    void qc.invalidateQueries({ queryKey: accountKeys.catalog() })
    void qc.invalidateQueries({ queryKey: accountKeys.counts() })
  })
}
