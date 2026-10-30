import { lazy } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { MailPlus, Mails } from 'lucide-react'
import { defineModule } from '@/core/module'
import { useMailRealtime } from './hooks'
import i18n from './i18n'

export default defineModule({
  id: 'mail',
  path: '/mail',
  page: lazy(() => import('./page')),
  permission: 'mail.use',
  nav: { group: 'workspace', icon: Mails, order: 25 },
  i18n,
  backend: 'mail',
  // guests open a shared inbox with only a link
  publicRoutes: [{ path: '/shared', page: lazy(() => import('./shared-page')), alwaysPublic: true }],
  useRealtime: useMailRealtime,
  useCommands: () => {
    const { t } = useTranslation()
    const navigate = useNavigate()
    return [{ id: 'mail.open', permission: 'mail.use', label: t('mail.title'), icon: MailPlus, run: () => navigate('/mail') }]
  },
})

export type { MailMessages } from './i18n'
