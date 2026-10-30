import { lazy } from 'react'
import { Settings } from 'lucide-react'
import { defineModule } from '@/core/module'
import i18n from './i18n'

export default defineModule({
  id: 'settings',
  path: '/settings',
  page: lazy(() => import('./page')),
  nav: { group: 'system', icon: Settings, order: 100 },
  i18n,
})
export type { SettingsMessages } from './i18n'
