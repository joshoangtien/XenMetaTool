import type { ComponentType, LazyExoticComponent } from 'react'
import type { LucideIcon } from 'lucide-react'
import type { Localized } from '@/core/i18n'

export type NavGroup = 'workspace' | 'shop' | 'system'

export type ModuleCommand = {
  id: string
  /** hidden when the user lacks it */
  permission?: string
  label: string
  icon: LucideIcon
  run: () => void | Promise<unknown>
}

/**
 * Feature-module contract. A module is a folder under `src/modules/<id>/` whose `index.ts` default-exports
 * `defineModule({...})`. The shell builds routes, sidebar, command palette and i18n from the registry.
 *
 * Rules (enforced by ESLint):
 *  - inside a module, import siblings relatively (`./api`)
 *  - other code may only import a module's public `index.ts` (`@/modules/tasks`), never its internals
 *  - core/ and shared/ never import modules/ or app/
 */
export type PublicRoute = {
  path: `/${string}`
  page: LazyExoticComponent<ComponentType>
  /** also reachable while signed in (links from e-mails, guest share links) */
  alwaysPublic?: boolean
}

export interface AppModule<Id extends string = string, Messages extends object = object> {
  /** unique, also the i18n namespace: t(`${id}.title`) is the page/nav title */
  id: Id
  /** signed-in screen (optional: a module may only contribute public routes or realtime hooks) */
  path?: `/${string}`
  /** lazy so each screen is its own chunk, loaded on first visit */
  page?: LazyExoticComponent<ComponentType>
  /** permission needed to see the screen / nav entry (UI gate; the backend enforces it again) */
  permission?: string
  /** screens reachable without signing in (login, password reset, …) */
  publicRoutes?: PublicRoute[]
  nav?: { group: NavGroup; icon: LucideIcon; order: number }
  i18n: Localized<Messages>
  /** backend module this screen needs; hidden when the backend has it disabled */
  backend?: string
  /** always-mounted hook: subscribe to realtime events and patch the query cache */
  useRealtime?: () => void
  /** command palette actions contributed by the module */
  useCommands?: () => ModuleCommand[]
}

export const defineModule = <const Id extends string, Messages extends object>(m: AppModule<Id, Messages>) => m
