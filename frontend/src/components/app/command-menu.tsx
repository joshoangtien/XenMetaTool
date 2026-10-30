import { useEffect } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Languages, Plus, SunMoon } from 'lucide-react'
import { allNav } from '@/lib/nav'
import { useTheme } from '@/lib/theme'
import { languages } from '@/i18n'
import { useTasks } from '@/hooks/use-tasks'
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
  CommandShortcut,
} from '@/components/ui/command'

export function CommandMenu({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { resolved, setTheme } = useTheme()
  const { create } = useTasks(60_000)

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
          {allNav.map(({ to, key, icon: Icon }) => (
            <CommandItem key={to} onSelect={run(() => navigate(to))}>
              <Icon />
              {t(`nav.${key}`)}
            </CommandItem>
          ))}
        </CommandGroup>
        <CommandSeparator />
        <CommandGroup heading={t('command.actions')}>
          <CommandItem onSelect={run(() => create().then(() => navigate('/tasks')))}>
            <Plus />
            {t('command.newTask')}
          </CommandItem>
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
