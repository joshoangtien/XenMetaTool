import { useSearchParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import { AlertTriangle } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { EmptyState, PageSkeleton } from '@/shared/components'
import { Editor } from './components/editor'
import { WorkflowList } from './components/workflow-list'
import { useWorkflow } from './hooks'

/** One route: the list, or the editor with `?id=<workflow>` (so the shell needs no nested routes). */
export default function Workflows() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const id = params.get('id')
  const { data, isPending, isError } = useWorkflow(id)
  const open = (next: string | null) => setParams(next ? { id: next } : {})

  if (!id) return <WorkflowList onOpen={open} />
  if (isPending) return <PageSkeleton />
  if (isError || !data)
    return (
      <EmptyState
        icon={AlertTriangle}
        title={t('workflows.notFound')}
        action={
          <Button variant="outline" size="sm" onClick={() => open(null)}>
            {t('workflows.back')}
          </Button>
        }
      />
    )
  return <Editor key={data.id} workflow={data} onBack={() => open(null)} />
}
