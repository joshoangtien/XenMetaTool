import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { Hexagon } from 'lucide-react'
import { LanguageSwitcher } from '@/shared/components/language-switcher'
import { ThemeSwitcher } from '@/shared/components/theme-switcher'
import { Card } from '@/shared/components/ui/card'

/** Centered card shared by every signed-out screen. */
export function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle?: string; children: ReactNode; footer?: ReactNode }) {
  const { t } = useTranslation()
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-y-auto px-4 py-10">
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-aurora" />
      <div className="absolute top-4 right-4 flex items-center gap-1.5">
        <ThemeSwitcher />
        <LanguageSwitcher />
      </div>
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ type: 'spring', stiffness: 380, damping: 32 }}
        className="relative w-full max-w-sm"
      >
        <Link to="/login" className="mb-6 flex items-center justify-center gap-3 outline-none">
          <span className="grid size-10 place-items-center rounded-xl bg-linear-to-br from-primary to-fuchsia-500 text-white shadow-lg shadow-primary/30">
            <Hexagon className="size-5" strokeWidth={2.5} />
          </span>
          <span className="text-lg font-semibold tracking-tight">{t('app.name')}</span>
        </Link>
        <Card className="gap-5 rounded-2xl p-6 shadow-soft">
          <div>
            <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
            {subtitle && <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>}
          </div>
          {children}
        </Card>
        {footer && <div className="mt-4 text-center text-sm text-muted-foreground">{footer}</div>}
      </motion.div>
    </div>
  )
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p role="alert" className="rounded-lg border border-destructive/25 bg-destructive/10 px-3 py-2 text-sm text-destructive">
      {message}
    </p>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return <p className="rounded-lg border border-info/25 bg-info/10 px-3 py-2 text-sm text-info">{children}</p>
}
