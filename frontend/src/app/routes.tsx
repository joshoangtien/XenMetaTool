import { Suspense } from 'react'
import { Navigate, Route, Routes, type Location } from 'react-router'
import { useTranslation } from 'react-i18next'
import { AlertTriangle, RotateCcw } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { EmptyState, ErrorBoundary, PageSkeleton } from '@/shared/components'
import { useEnabledModules } from './system'

function ModuleError({ reset }: { reset: () => void }) {
  const { t } = useTranslation()
  return (
    <EmptyState
      icon={AlertTriangle}
      title={t('error.title')}
      hint={t('error.desc')}
      action={
        <Button variant="outline" size="sm" onClick={reset}>
          <RotateCcw /> {t('common.retry')}
        </Button>
      }
    />
  )
}

/** One route per module; each is lazy-loaded and isolated by its own error boundary. */
export function AppRoutes({ location }: { location: Location }) {
  const enabled = useEnabledModules()
  return (
    <Routes location={location}>
      {enabled.map(({ id, path, page: Page }) => (
        <Route
          key={id}
          path={path}
          element={
            <ErrorBoundary resetKey={location.pathname} fallback={(reset) => <ModuleError reset={reset} />}>
              <Suspense fallback={<PageSkeleton />}>
                <Page />
              </Suspense>
            </ErrorBoundary>
          }
        />
      ))}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
