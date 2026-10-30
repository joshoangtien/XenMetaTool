/**
 * Module registry — the only list of features. To add one:
 *   1. create `src/modules/<id>/` with `index.ts` (defineModule), `page.tsx`, `i18n.ts`
 *   2. import it here
 * Routes, sidebar, command palette, realtime hooks and translations are wired automatically.
 */
import accounts from './accounts'
import dashboard from './dashboard'
import settings from './settings'
import tasks from './tasks'

export const modules = [dashboard, accounts, tasks, settings] as const

export type RegisteredModule = (typeof modules)[number]
