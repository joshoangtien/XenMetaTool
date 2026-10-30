import { lazy } from 'react'
import { UsersRound } from 'lucide-react'
import { defineModule } from '@/core/module'
import { useAccountsRealtime } from './hooks'
import i18n from './i18n'

export default defineModule({
  id: 'accounts',
  path: '/accounts',
  page: lazy(() => import('./page')),
  permission: 'accounts.read',
  nav: { group: 'workspace', icon: UsersRound, order: 20 },
  i18n,
  backend: 'accounts',
  useRealtime: useAccountsRealtime,
})

export type { Account } from './types'
export type { AccountsMessages } from './i18n'
