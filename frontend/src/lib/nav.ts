import { LayoutDashboard, ListTodo, Settings, UsersRound, type LucideIcon } from 'lucide-react'

export type NavKey = 'dashboard' | 'tasks' | 'accounts' | 'settings'
export type NavItem = { to: string; key: NavKey; icon: LucideIcon }

export const navGroups: { key: 'workspace' | 'system'; items: NavItem[] }[] = [
  {
    key: 'workspace',
    items: [
      { to: '/', key: 'dashboard', icon: LayoutDashboard },
      { to: '/accounts', key: 'accounts', icon: UsersRound },
      { to: '/tasks', key: 'tasks', icon: ListTodo },
    ],
  },
  { key: 'system', items: [{ to: '/settings', key: 'settings', icon: Settings }] },
]

export const allNav = navGroups.flatMap((g) => g.items)
export const findNav = (path: string) => allNav.find((i) => i.to === path) ?? allNav[0]
