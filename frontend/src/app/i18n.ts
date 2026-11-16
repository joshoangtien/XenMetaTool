import { initI18n, type coreMessages } from '@/core/i18n'
import { setMenus } from '@/core/menus'
import { modules } from '@/modules'
import type { AccountsMessages } from '@/modules/accounts'
import type { AuthMessages } from '@/modules/auth'
import type { CatalogMessages } from '@/modules/catalog'
import type { DashboardMessages } from '@/modules/dashboard'
import type { LicensesMessages } from '@/modules/licenses'
import type { MailMessages } from '@/modules/mail'
import type { ProfileMessages } from '@/modules/profile'
import type { SettingsMessages } from '@/modules/settings'
import type { ShopMessages, ShopScreenMessages } from '@/modules/shop'
import type { TasksMessages } from '@/modules/tasks'
import type { UsersMessages } from '@/modules/users'
import type { WorkflowsMessages } from '@/modules/workflows'

/** Typed keys for `t()`. Listed explicitly (not derived from the registry) to avoid a type cycle:
 *  modules use `t` inside their manifest. `registry.test.ts` checks this matches the registry. */
type ModuleMessages = {
  accounts: AccountsMessages
  auth: AuthMessages
  catalog: CatalogMessages
  dashboard: DashboardMessages
  licenses: LicensesMessages
  mail: MailMessages
  profile: ProfileMessages
  settings: SettingsMessages
  shop: ShopMessages
  shopCatalog: ShopScreenMessages
  shopOrders: ShopScreenMessages
  shopWarranty: ShopScreenMessages
  shopCustomers: ShopScreenMessages
  shopMoney: ShopScreenMessages
  shopMarketing: ShopScreenMessages
  shopReports: ShopScreenMessages
  shopBlog: ShopScreenMessages
  tasks: TasksMessages
  users: UsersMessages
  workflows: WorkflowsMessages
}
export type Resources = (typeof coreMessages)['vi'] & ModuleMessages

declare module 'i18next' {
  interface CustomTypeOptions {
    resources: { translation: Resources }
  }
}

export const i18n = initI18n(Object.fromEntries(modules.map((m) => [m.id, m.i18n])))

// bảng menu → quyền cho màn Vai trò (cùng nguồn với việc ẩn menu/route)
setMenus(
  modules.flatMap((m) =>
    m.nav ? [{ id: m.id, permission: 'permission' in m ? m.permission : undefined, group: m.nav.group, order: m.nav.order }] : [],
  ),
)
