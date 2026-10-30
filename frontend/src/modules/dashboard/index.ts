import { lazy } from 'react'
import { LayoutDashboard } from 'lucide-react'
import { defineModule } from '@/core/module'
import i18n from './i18n'

export default defineModule({
  id: 'dashboard',
  path: '/',
  page: lazy(() => import('./page')),
  permission: 'tasks.read',
  nav: { group: 'workspace', icon: LayoutDashboard, order: 10 },
  i18n,
  backend: 'tasks',
})
export type { DashboardMessages } from './i18n'
