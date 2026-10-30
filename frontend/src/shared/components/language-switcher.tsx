import { useTranslation } from 'react-i18next'
import { Check, Languages } from 'lucide-react'
import { languages } from '@/core/i18n'
import { LangCode } from './lang-code'
import { Button } from '@/shared/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/shared/components/ui/dropdown-menu'

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation()
  const current = languages.find((l) => l.code === i18n.resolvedLanguage) ?? languages[0]

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" className="gap-1.5 text-muted-foreground" aria-label={t('language.label')}>
          <Languages />
          <span className="text-xs font-semibold uppercase">{current.code}</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-44">
        <DropdownMenuLabel>{t('language.label')}</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {languages.map((l) => (
          <DropdownMenuItem key={l.code} onSelect={() => i18n.changeLanguage(l.code)}>
            <LangCode code={l.code} />
            {l.label}
            {l.code === current.code && <Check className="ml-auto text-primary" />}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
