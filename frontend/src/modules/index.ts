/**
 * Module registry — the only list of features. To add one:
 *   1. create `src/modules/<id>/` with `index.ts` (defineModule), `page.tsx`, `i18n.ts`
 *   2. import it here and add its messages type to `ModuleMessages` in `src/app/i18n.ts`
 * Routes, sidebar, command palette, realtime hooks, permissions and translations are wired automatically.
 */
import accounts from './accounts'
import auth from './auth'
import catalog from './catalog'
import dashboard from './dashboard'
import licenses from './licenses'
import mail from './mail'
import profile from './profile'
import settings from './settings'
import shop from './shop'
import shopCatalog from './shopCatalog'
import tasks from './tasks'
import users from './users'
import workflows from './workflows'

export const modules = [dashboard, accounts, mail, tasks, workflows, shop, shopCatalog, users, catalog, licenses, settings, profile, auth] as const

export type RegisteredModule = (typeof modules)[number]
