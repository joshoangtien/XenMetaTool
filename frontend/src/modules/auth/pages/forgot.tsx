import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Loader2, MailCheck } from 'lucide-react'
import { describeError } from '@/core/i18n/errors'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { authApi, useAuthConfig } from '../api'
import { AuthLayout, FormError, Notice } from '../components/auth-layout'

export default function ForgotPasswordPage() {
  const { t } = useTranslation()
  const { data: config } = useAuthConfig()
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setPending(true)
    setError(null)
    try {
      await authApi.forgot(email)
      setSent(true)
    } catch (err) {
      setError(describeError(err))
    } finally {
      setPending(false)
    }
  }

  const back = (
    <Link to="/login" className="font-medium text-primary hover:underline">
      {t('auth.back')}
    </Link>
  )

  return (
    <AuthLayout title={t('auth.forgot.heading')} subtitle={t('auth.forgot.sub')} footer={back}>
      {config && !config.mail_enabled ? (
        <Notice>{t('auth.forgot.disabled')}</Notice>
      ) : sent ? (
        <div className="flex flex-col items-center gap-3 text-center text-sm text-muted-foreground">
          <MailCheck className="size-10 text-success" />
          {t('auth.forgot.sent')}
          <Link to="/reset-password" className="text-primary hover:underline">
            {t('auth.forgot.haveCode')}
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="grid gap-4" noValidate>
          <FormError message={error} />
          <div className="grid gap-2">
            <Label htmlFor="email">{t('auth.email')}</Label>
            <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="rounded-xl" />
          </div>
          <Button type="submit" disabled={pending || !email} className="rounded-xl">
            {pending && <Loader2 className="animate-spin" />} {t('auth.forgot.submit')}
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
