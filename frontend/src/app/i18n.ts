import { initI18n, type coreMessages } from '@/core/i18n'
import { modules } from '@/modules'
import type { AccountsMessages } from '@/modules/accounts'
import type { DashboardMessages } from '@/modules/dashboard'
import type { SettingsMessages } from '@/modules/settings'
import type { TasksMessages } from '@/modules/tasks'

/** Typed keys for `t()`. Listed explicitly (not derived from the registry) to avoid a type cycle:
 *  modules use `t` inside their manifest. `registry.test.ts` checks this matches the registry. */
type ModuleMessages = {
  accounts: AccountsMessages
  dashboard: DashboardMessages
  settings: SettingsMessages
  tasks: TasksMessages
}
export type Resources = (typeof coreMessages)['vi'] & ModuleMessages

declare module 'i18next' {
  interface CustomTypeOptions {
    resources: { translation: Resources }
  }
}

export const i18n = initI18n(Object.fromEntries(modules.map((m) => [m.id, m.i18n])))
