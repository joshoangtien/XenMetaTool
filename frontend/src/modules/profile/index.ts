import { lazy } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { KeyRound } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { session } from '@/core/auth'
import { defineModule } from '@/core/module'
import { useRealtimeEvent } from '@/core/realtime'
import i18n from './i18n'

export default defineModule({
  id: 'profile',
  path: '/profile',
  page: lazy(() => import('./page')),
  i18n,
  // the server targets these at the signed-in user only
  useRealtime: () => {
    const qc = useQueryClient()
    useRealtimeEvent('user.updated', () => void session.reloadUser())
    useRealtimeEvent<{ ids: string[] }>('auth.sessions.revoked', ({ data }) => {
      const current = session.get().sessionId
      if (current && data.ids.includes(current)) session.expire()
      else void qc.invalidateQueries({ queryKey: ['profile', 'sessions'] })
    })
  },
  useCommands: () => {
    const { t } = useTranslation()
    const navigate = useNavigate()
    return [{ id: 'profile.redeem', label: t('profile.key'), icon: KeyRound, run: () => navigate('/profile') }]
  },
})

export type { ProfileMessages } from './i18n'
