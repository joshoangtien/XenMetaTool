import { Suspense } from 'react'
import { Navigate, Route, Routes, type Location } from 'react-router'
import { useTranslation } from 'react-i18next'
import { AlertTriangle, RotateCcw } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { EmptyState, ErrorBoundary, PageSkeleton } from '@/shared/components'
import { useEnabledModules } from './system'

function ModuleError({ reset, error }: { reset: () => void; error: Error }) {
  const { t } = useTranslation()
  return (
    <EmptyState
      icon={AlertTriangle}
      title={t('error.title')}
      // the real message is only useful (and safe to show) while developing
      hint={import.meta.env.DEV ? error.message : t('error.desc')}
      action={
        <Button variant="outline" size="sm" onClick={reset}>
          <RotateCcw /> {t('common.retry')}
        </Button>
      }
    />
  )
}

/** One route per module the user may open; each is lazy-loaded and isolated by its own error boundary. */
export function AppRoutes({ location }: { location: Location }) {
  const enabled = useEnabledModules()
  // e.g. no tasks.read → no dashboard; land on the first screen they can open
  const home = enabled.find((m) => m.path === '/')?.path ?? enabled[0]?.path ?? '/profile'
  return (
    <Routes location={location}>
      {enabled.map(({ id, path, page: Page }) => (
        <Route
          key={id}
          path={path}
          element={
            <ErrorBoundary resetKey={location.pathname} fallback={(reset, error) => <ModuleError reset={reset} error={error} />}>
              <Suspense fallback={<PageSkeleton />}>
                <Page />
              </Suspense>
            </ErrorBoundary>
          }
        />
      ))}
      <Route path="*" element={<Navigate to={home} replace />} />
    </Routes>
  )
}
