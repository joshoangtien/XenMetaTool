import { useQuery } from '@tanstack/react-query'
import { api } from '@/core/api'
import { useCan, useSession } from '@/core/auth'
import { modules, type RegisteredModule } from '@/modules'

export type SystemInfo = { version: string; env: string; instance: string; modules: string[]; realtime: string }

export function useSystemInfo() {
  const signedIn = useSession().status === 'authenticated'
  return useQuery({ queryKey: ['system', 'info'], queryFn: () => api<SystemInfo>('/system/info'), staleTime: 5 * 60_000, enabled: signedIn })
}

type ScreenModule = RegisteredModule & { path: string; page: NonNullable<RegisteredModule['page']> }

/** Signed-in screens the user may open: backend module enabled (once /system/info answers) and permission held. */
export function useEnabledModules(): ScreenModule[] {
  const { data } = useSystemInfo()
  const can = useCan()
  return modules.filter(
    (m): m is ScreenModule =>
      !!m.path && !!m.page && (!m.backend || !data || data.modules.includes(m.backend)) && (!('permission' in m) || !m.permission || can(m.permission)),
  )
}

type NavModule = ScreenModule & { nav: NonNullable<RegisteredModule['nav']> }

export const navModules = (list: readonly ScreenModule[]) =>
  list.filter((m): m is NavModule => !!m.nav).sort((a, b) => a.nav.order - b.nav.order)
