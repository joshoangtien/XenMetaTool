import { lazy } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { KeyRound } from 'lucide-react'
import { defineModule } from '@/core/module'
import { useRealtimeEvent } from '@/core/realtime'
import i18n from './i18n'

export default defineModule({
  id: 'licenses',
  path: '/licenses',
  page: lazy(() => import('./page')),
  permission: 'licenses.read',
  nav: { group: 'system', icon: KeyRound, order: 85 },
  i18n,
  backend: 'licenses',
  useRealtime: () => {
    const qc = useQueryClient()
    useRealtimeEvent('licenses.changed', () => void qc.invalidateQueries({ queryKey: ['licenses'] }))
  },
})

export type { LicensesMessages } from './i18n'
