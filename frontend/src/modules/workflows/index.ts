import { lazy } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Workflow } from 'lucide-react'
import { defineModule } from '@/core/module'
import { useWorkflowsRealtime } from './hooks'
import i18n from './i18n'

export default defineModule({
  id: 'workflows',
  path: '/workflows',
  page: lazy(() => import('./page')),
  permission: 'workflows.read',
  nav: { group: 'workspace', icon: Workflow, order: 35 },
  i18n,
  backend: 'workflows',
  useRealtime: useWorkflowsRealtime,
  useCommands: () => {
    const { t } = useTranslation()
    const navigate = useNavigate()
    return [{ id: 'workflows.open', permission: 'workflows.read', label: t('workflows.title'), icon: Workflow, run: () => navigate('/workflows') }]
  },
})

export type { WorkflowsMessages } from './i18n'
