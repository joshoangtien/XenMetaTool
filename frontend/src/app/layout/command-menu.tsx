import { useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Languages, SunMoon } from 'lucide-react'
import { useCan } from '@/core/auth'
import { useTheme } from '@/core/theme'
import { languages } from '@/core/i18n'
import { modules } from '@/modules'
import { navModules, useEnabledModules } from '../system'
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
  CommandShortcut,
} from '@/shared/components/ui/command'

export function CommandMenu({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { resolved, setTheme } = useTheme()
  const nav = navModules(useEnabledModules())
  // registry order is static, so calling each module's hook in a loop keeps hook order stable
  const can = useCan()
  const commands = modules.flatMap((m) => ('useCommands' in m ? (m.useCommands?.() ?? []) : [])).filter((c) => !c.permission || can(c.permission))

  // close when the route changes underneath (back button, link elsewhere)
  const { pathname } = useLocation()
  useEffect(() => onOpenChange(false), [pathname, onOpenChange])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        onOpenChange(!open)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onOpenChange])

  const run = (fn: () => void) => () => {
    onOpenChange(false)
    fn()
  }

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} title={t('header.search')} description={t('header.search')}>
      <CommandInput placeholder={t('command.placeholder')} />
      <CommandList>
        <CommandEmpty>{t('command.empty')}</CommandEmpty>
        <CommandGroup heading={t('command.navigation')}>
          {nav.map(({ id, path, nav: n }) => (
            <CommandItem key={id} onSelect={run(() => navigate(path))}>
              <n.icon />
              {t(`${id}.title`)}
            </CommandItem>
          ))}
        </CommandGroup>
        <CommandSeparator />
        <CommandGroup heading={t('command.actions')}>
          {commands.map(({ id, label, icon: Icon, run: action }) => (
            <CommandItem key={id} onSelect={run(() => void action())}>
              <Icon />
              {label}
            </CommandItem>
          ))}
          <CommandItem onSelect={run(() => setTheme(resolved === 'dark' ? 'light' : 'dark'))}>
            <SunMoon />
            {t('command.toggleTheme')}
          </CommandItem>
        </CommandGroup>
        <CommandSeparator />
        <CommandGroup heading={t('language.label')}>
          {languages.map((l) => (
            <CommandItem key={l.code} onSelect={run(() => i18n.changeLanguage(l.code))}>
              <Languages />
              {l.label}
              <CommandShortcut>{l.code.toUpperCase()}</CommandShortcut>
            </CommandItem>
          ))}
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  )
}
