import { lazy } from 'react'
import { defineModule } from '@/core/module'
import i18n from './i18n'

/** Signed-out screens. No nav entry; the shell shows these when there's no session. */
export default defineModule({
  id: 'auth',
  i18n,
  publicRoutes: [
    { path: '/login', page: lazy(() => import('./pages/login')) },
    { path: '/register', page: lazy(() => import('./pages/register')) },
    { path: '/forgot-password', page: lazy(() => import('./pages/forgot')) },
    { path: '/reset-password', page: lazy(() => import('./pages/reset')), alwaysPublic: true },
    { path: '/verify-email', page: lazy(() => import('./pages/verify')), alwaysPublic: true },
  ],
})

export type { AuthMessages } from './i18n'
