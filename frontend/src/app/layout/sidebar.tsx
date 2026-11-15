import { NavLink, useLocation } from 'react-router'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { Hexagon, PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { cn } from '@/shared/lib/utils'
import type { NavGroup } from '@/core/module'
import { navModules, useEnabledModules } from '../system'
import { Button } from '@/shared/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'

const spring = { type: 'spring', stiffness: 420, damping: 36 } as const

export function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle?: () => void }) {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const items = navModules(useEnabledModules())
  const navGroups = (['workspace', 'shop', 'system'] as const satisfies NavGroup[])
    .map((key) => ({ key, items: items.filter((m) => m.nav.group === key) }))
    .filter((g) => g.items.length)
  // mục đang mở = đường dẫn khớp dài nhất (/shop/catalog không làm sáng cả /shop)
  const activePath = items
    .map((m) => m.path)
    .filter((to) => (to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(`${to}/`)))
    .sort((a, b) => b.length - a.length)[0]

  const fade = {
    initial: { opacity: 0, x: -6 },
    animate: { opacity: 1, x: 0, transition: { delay: 0.08 } },
  }

  return (
    <motion.aside
      animate={{ width: collapsed ? 72 : 248 }}
      transition={spring}
      className="relative z-20 flex shrink-0 flex-col border-r border-sidebar-border bg-sidebar/80 backdrop-blur-xl"
    >
      {/* brand */}
      <div className="flex h-16 items-center gap-3 px-[18px]">
        <motion.div
          whileHover={{ rotate: 30, scale: 1.05 }}
          transition={spring}
          className="grid size-9 shrink-0 place-items-center rounded-xl bg-linear-to-br from-primary to-fuchsia-500 text-white shadow-lg shadow-primary/30"
        >
          <Hexagon className="size-[18px]" strokeWidth={2.5} />
        </motion.div>
        {!collapsed && (
          <motion.div {...fade} className="min-w-0 leading-tight">
            <div className="truncate text-sm font-semibold tracking-tight">{t('app.name')}</div>
            <div className="truncate text-xs text-muted-foreground">{t('app.tagline')}</div>
          </motion.div>
        )}
      </div>

      {/* nav */}
      <nav className="flex-1 space-y-6 overflow-x-hidden overflow-y-auto px-3 py-3">
        {navGroups.map((group) => (
          <div key={group.key}>
            <div className="mb-1.5 h-4 overflow-hidden px-3 text-[11px] font-medium tracking-wider whitespace-nowrap text-muted-foreground/70 uppercase">
              {!collapsed && <motion.span {...fade}>{t(`nav.${group.key}`)}</motion.span>}
            </div>
            <div className="space-y-1">
              {group.items.map(({ id, path: to, nav }) => {
                const Icon = nav.icon
                // isActive is computed here and className stays a plain string: Radix's
                // TooltipTrigger (asChild) merges className as a string, which breaks
                // NavLink's function-style className and leaves the link unstyled.
                const isActive = to === activePath
                return (
                  // Always wrapped in a Tooltip (only enabled when collapsed) so the link
                  // never remounts when the sidebar is toggled.
                  <Tooltip key={to} open={collapsed ? undefined : false}>
                    <TooltipTrigger asChild>
                      <NavLink
                        to={to}
                        end={to === '/'}
                        className={cn(
                          'relative flex h-10 items-center gap-3 rounded-xl px-3 text-sm font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring',
                          isActive ? 'text-foreground' : 'text-muted-foreground hover:text-foreground',
                        )}
                      >
                        {isActive && (
                          <motion.span
                            layoutId="nav-active"
                            transition={spring}
                            className="absolute inset-0 rounded-xl border border-border bg-card shadow-soft"
                          />
                        )}
                        <Icon className={cn('relative size-[18px] shrink-0', isActive && 'text-primary')} />
                        {!collapsed && (
                          <motion.span {...fade} className="relative truncate">
                            {t(`${id}.title`)}
                          </motion.span>
                        )}
                      </NavLink>
                    </TooltipTrigger>
                    <TooltipContent side="right">{t(`${id}.title`)}</TooltipContent>
                  </Tooltip>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      {onToggle && (
      <div className="p-3">
        <Button
          variant="ghost"
          onClick={onToggle}
          className={cn('w-full text-muted-foreground', collapsed ? 'justify-center px-0' : 'justify-start')}
        >
          {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
          {!collapsed && <motion.span {...fade}>{t('nav.collapse')}</motion.span>}
        </Button>
      </div>
      )}
    </motion.aside>
  )
}
