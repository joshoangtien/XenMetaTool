import { lazy } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ShieldCheck } from 'lucide-react'
import { defineModule } from '@/core/module'
import { useRealtimeEvent } from '@/core/realtime'
import i18n from './i18n'

export default defineModule({
  id: 'users',
  path: '/users',
  page: lazy(() => import('./page')),
  permission: 'users.read',
  nav: { group: 'system', icon: ShieldCheck, order: 80 },
  i18n,
  backend: 'auth',
  useRealtime: () => {
    const qc = useQueryClient()
    // only delivered to holders of users.read / roles.read
    useRealtimeEvent('users.changed', () => void qc.invalidateQueries({ queryKey: ['users'] }))
    useRealtimeEvent('roles.changed', () => void qc.invalidateQueries({ queryKey: ['roles'] }))
  },
})

export type { UsersMessages } from './i18n'
