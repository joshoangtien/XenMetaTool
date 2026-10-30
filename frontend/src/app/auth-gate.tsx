import { Suspense, useEffect, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'
import { Loader2 } from 'lucide-react'
import { session, useSession } from '@/core/auth'
import { modules } from '@/modules'

const publicRoutes = modules.flatMap((m) => ('publicRoutes' in m ? (m.publicRoutes ?? []) : []))
// links from e-mails must open whether or not someone is signed in
const ALWAYS_PUBLIC = new Set(['/reset-password', '/verify-email'])

function Splash() {
  return (
    <div className="grid min-h-screen place-items-center" aria-busy="true">
      <Loader2 className="size-6 animate-spin text-muted-foreground" />
    </div>
  )
}

/** Signed out → login & co. Signed in → the app shell. Restores the session from the refresh cookie on startup. */
export function AuthGate({ children }: { children: ReactNode }) {
  const state = useSession()
  const location = useLocation()

  useEffect(() => {
    void session.bootstrap()
  }, [])

  if (state.status === 'loading') return <Splash />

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
