import { lazy } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { FolderTree } from 'lucide-react'
import { defineModule } from '@/core/module'
import { useRealtimeEvent } from '@/core/realtime'
import { catalogKeys } from './api'
import i18n from './i18n'

export default defineModule({
  id: 'catalog',
  path: '/catalog',
  page: lazy(() => import('./page')),
  permission: 'accounts.catalog',
  nav: { group: 'system', icon: FolderTree, order: 83 },
  i18n,
  backend: 'accounts',
  useRealtime: () => {
    const qc = useQueryClient()
    useRealtimeEvent('accounts.catalog', () => void qc.invalidateQueries({ queryKey: catalogKeys.all }))
  },
})

export type { CatalogMessages } from './i18n'
