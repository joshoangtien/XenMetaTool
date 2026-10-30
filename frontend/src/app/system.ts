import { useQuery } from '@tanstack/react-query'
import { api } from '@/core/api'
import { modules, type RegisteredModule } from '@/modules'

export type SystemInfo = { version: string; env: string; instance: string; modules: string[]; realtime: string }

export function useSystemInfo() {
  return useQuery({ queryKey: ['system', 'info'], queryFn: () => api<SystemInfo>('/system/info'), staleTime: 5 * 60_000 })
}

/** Modules whose backend counterpart is enabled (all of them until /system/info answers). */
export function useEnabledModules() {
  const { data } = useSystemInfo()
  return data ? modules.filter((m) => !m.backend || data.modules.includes(m.backend)) : modules
}

type NavModule = RegisteredModule & { nav: NonNullable<RegisteredModule['nav']> }

export const navModules = (list: readonly RegisteredModule[]) =>
  list.filter((m): m is NavModule => !!m.nav).sort((a, b) => a.nav.order - b.nav.order)
