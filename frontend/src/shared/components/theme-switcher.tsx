import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { Monitor, Moon, Sun } from 'lucide-react'
import { cn } from '@/shared/lib/utils'
import { useTheme, type Theme } from '@/core/theme'

const themeOptions: { value: Theme; icon: typeof Sun }[] = [
  { value: 'light', icon: Sun },
  { value: 'dark', icon: Moon },
  { value: 'system', icon: Monitor },
]

/** Segmented control: light / dark / system, with a sliding thumb. */
export function ThemeSwitcher({ withLabels = false, className }: { withLabels?: boolean; className?: string }) {
  const { t } = useTranslation()
  const { theme, setTheme } = useTheme()

  return (
    <div role="radiogroup" aria-label={t('theme.label')} className={cn('inline-flex rounded-xl border bg-muted/60 p-1', className)}>
      {themeOptions.map(({ value, icon: Icon }) => {
        const active = theme === value
        return (
          <button
            key={value}
            role="radio"
            aria-checked={active}
            title={t(`theme.${value}`)}
            onClick={() => setTheme(value)}
            className={cn(
              'relative flex h-7 items-center gap-1.5 rounded-lg px-2 text-xs font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring',
              active ? 'text-foreground' : 'text-muted-foreground hover:text-foreground',
              withLabels && 'flex-1 justify-center px-3',
            )}
          >
            {active && (
              <motion.span
                layoutId={withLabels ? 'theme-thumb-lg' : 'theme-thumb'}
                transition={{ type: 'spring', stiffness: 500, damping: 38 }}
                className="absolute inset-0 rounded-lg bg-card shadow-soft ring-1 ring-border"
              />
            )}
            <Icon className="relative size-3.5" />
            {withLabels && <span className="relative">{t(`theme.${value}`)}</span>}
          </button>
        )
      })}
    </div>
  )
}
