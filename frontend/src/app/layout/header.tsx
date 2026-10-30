import { useLocation } from 'react-router'
import { AnimatePresence, motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { ChevronRight, Search } from 'lucide-react'
import { modules } from '@/modules'
import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'
import { Avatar, AvatarFallback } from '@/shared/components/ui/avatar'
import { Separator } from '@/shared/components/ui/separator'
import { LanguageSwitcher } from '@/shared/components/language-switcher'
import { ThemeSwitcher } from '@/shared/components/theme-switcher'
import { BackendStatus } from './backend-status'
import { NotificationsMenu } from './notifications-menu'

const findModule = (path: string) =>
  modules.find((m) => (m.path === '/' ? path === '/' : path.startsWith(m.path))) ?? modules[0]

export function Header({ onSearch }: { onSearch: () => void }) {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const page = findModule(pathname)

  return (
    <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center gap-3 border-b bg-background/70 px-4 backdrop-blur-xl sm:px-6">
      {/* breadcrumb */}
      <div className="flex min-w-0 items-center gap-1.5 text-sm">
        <span className="hidden text-muted-foreground sm:inline">{t('app.name')}</span>
        <ChevronRight className="hidden size-3.5 text-muted-foreground/60 sm:inline" />
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={page.id}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.15 }}
            className="truncate font-medium"
          >
            {t(`${page.id}.title`)}
          </motion.span>
        </AnimatePresence>
      </div>

      {/* search → command palette */}
      <button
        onClick={onSearch}
        className="group mx-auto hidden h-9 w-full max-w-sm items-center gap-2 rounded-xl border bg-card/60 px-3 text-sm text-muted-foreground shadow-soft transition-all outline-none hover:border-primary/40 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:flex"
      >
        <Search className="size-4" />
        <span className="truncate">{t('header.search')}</span>
        <Kbd className="ml-auto">Ctrl K</Kbd>
      </button>

      <div className="ml-auto flex items-center gap-1.5 md:ml-0">
        <Button variant="ghost" size="icon-sm" className="md:hidden" onClick={onSearch} aria-label={t('header.search')}>
          <Search />
        </Button>
        <BackendStatus />
        <Separator orientation="vertical" className="mx-1 h-5!" />
        <ThemeSwitcher className="hidden lg:inline-flex" />
        <LanguageSwitcher />
        <NotificationsMenu />
        <Avatar className="ml-1 size-8 ring-2 ring-border">
          <AvatarFallback className="bg-linear-to-br from-primary/20 to-fuchsia-500/20 text-xs font-semibold">XM</AvatarFallback>
        </Avatar>
      </div>
    </header>
  )
}
