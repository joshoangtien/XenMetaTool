import { Suspense, useCallback, useEffect, useState, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Loader2, RotateCcw, ServerCrash } from 'lucide-react'
import { waitForBackend } from '@/core/api'
import { session, useSession } from '@/core/auth'
import { Button } from '@/shared/components/ui/button'
import { modules } from '@/modules'

const publicRoutes = modules.flatMap((m) => ('publicRoutes' in m ? (m.publicRoutes ?? []) : []))
// links from e-mails must open whether or not someone is signed in
const ALWAYS_PUBLIC = new Set(['/reset-password', '/verify-email'])

function Splash({ message }: { message?: string }) {
  return (
    <div className="grid min-h-screen place-items-center" aria-busy="true">
      <div className="flex flex-col items-center gap-3 text-sm text-muted-foreground">
        <Loader2 className="size-6 animate-spin" />
        {message}
      </div>
    </div>
  )
}

function BackendDown({ onRetry }: { onRetry: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="grid min-h-screen place-items-center px-4">
      <div role="alert" className="flex max-w-sm flex-col items-center gap-3 text-center">
        <ServerCrash className="size-10 text-destructive" />
        <div className="font-medium">{t('startup.failed')}</div>
        <p className="text-sm text-muted-foreground">{t('startup.failedHint')}</p>
        <Button variant="outline" onClick={onRetry}>
          <RotateCcw /> {t('common.retry')}
        </Button>
      </div>
    </div>
  )
}

/** Wait for the backend, then try to resume the session. 'slow' shows a hint after a moment. */
function useStartup() {
  const [phase, setPhase] = useState<'starting' | 'slow' | 'ready' | 'down'>('starting')
  const start = useCallback(() => {
    const ctrl = new AbortController()
    setPhase('starting')
    const slow = setTimeout(() => setPhase((p) => (p === 'starting' ? 'slow' : p)), 800)
    void waitForBackend({ signal: ctrl.signal }).then(async (up) => {
      clearTimeout(slow)
      if (ctrl.signal.aborted) return
      if (!up) return setPhase('down')
      await session.bootstrap()
      setPhase('ready')
    })
    return () => {
      clearTimeout(slow)
      ctrl.abort()
    }
  }, [])
  return { phase, start }
}

/** Signed out → login & co. Signed in → the app shell. Restores the session from the refresh cookie on startup. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const state = useSession()
  const location = useLocation()
  const { phase, start } = useStartup()

  useEffect(() => start(), [start])

  if (phase === 'down') return <BackendDown onRetry={start} />
  if (phase !== 'ready' || state.status === 'loading') return <Splash message={phase === 'slow' ? t('startup.connecting') : undefined} />

  const isPublic = publicRoutes.some((r) => r.path === location.pathname)
  if (state.status === 'authenticated' && !ALWAYS_PUBLIC.has(location.pathname)) {
    return isPublic ? <Navigate to="/" replace /> : children
  }

  return (
    <Suspense fallback={<Splash />}>
      <Routes>
        {publicRoutes.map(({ path, page: Page }) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        <Route path="*" element={<Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />} />
      </Routes>
    </Suspense>
  )
}
