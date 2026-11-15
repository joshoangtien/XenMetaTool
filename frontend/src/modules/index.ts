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
import shopBlog from './shopBlog'
import shopCatalog from './shopCatalog'
import shopCustomers from './shopCustomers'
import shopMarketing from './shopMarketing'
import shopMoney from './shopMoney'
import shopOrders from './shopOrders'
import shopReports from './shopReports'
import shopWarranty from './shopWarranty'
import tasks from './tasks'
import users from './users'
import workflows from './workflows'

export const modules = [dashboard, accounts, mail, tasks, workflows, shop, shopCatalog, shopOrders, shopWarranty, shopCustomers, shopMoney, shopMarketing, shopReports, shopBlog, users, catalog, licenses, settings, profile, auth] as const

export type RegisteredModule = (typeof modules)[number]
