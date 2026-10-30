import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Loader2 } from 'lucide-react'
import { session } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { PasswordInput } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { authApi, useAuthConfig } from '../api'
import { AuthLayout, FormError, Notice } from '../components/auth-layout'

export default function RegisterPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: config } = useAuthConfig()
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm: '' })
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (form.password !== form.confirm) return setError(t('auth.mismatch'))
    setPending(true)
    setError(null)
    try {
      const res = await authApi.register({ email: form.email, password: form.password, name: form.name })
      if (res.email_verification_sent) toast.success(t('auth.register.verifySent'))
      void qc.invalidateQueries({ queryKey: ['auth', 'config'] })
      try {
        await session.login(form.email, form.password, true)
        navigate('/', { replace: true })
      } catch {
        navigate('/login', { replace: true }) // e.g. verification required first
      }
    } catch (err) {
      setError(describeError(err))
    } finally {
      setPending(false)
    }
  }

  const closed = config?.registration_open === false
  return (
    <AuthLayout
      title={t('auth.register.heading')}
      subtitle={t('auth.register.sub')}
      footer={
        <>
          {t('auth.register.hasAccount')}{' '}
          <Link to="/login" className="font-medium text-primary hover:underline">
            {t('auth.login.submit')}
          </Link>
        </>
      }
    >
      {closed ? (
        <Notice>{t('auth.register.closed')}</Notice>
      ) : (
        <form onSubmit={submit} className="grid gap-4" noValidate>
          {config && !config.has_users && <Notice>{t('auth.register.firstAdmin')}</Notice>}
          <FormError message={error} />
          <div className="grid gap-2">
            <Label htmlFor="name">{t('auth.name')}</Label>
            <Input id="name" autoComplete="name" value={form.name} onChange={set('name')} className="rounded-xl" maxLength={120} />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="email">{t('auth.email')}</Label>
            <Input id="email" type="email" autoComplete="email" required value={form.email} onChange={set('email')} className="rounded-xl" />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="password">{t('auth.password')}</Label>
            <PasswordInput
              id="password"
              autoComplete="new-password"
              required
              minLength={10}
              maxLength={128}
              value={form.password}
              onChange={set('password')}
              className="rounded-xl"
              showLabel={t('auth.show')}
              hideLabel={t('auth.hide')}
              aria-describedby="password-hint"
            />
            <p id="password-hint" className="text-xs text-muted-foreground">
              {t('auth.passwordHint')}
            </p>
          </div>
          <div className="grid gap-2">
            <Label htmlFor="confirm">{t('auth.confirmPassword')}</Label>
            <PasswordInput
              id="confirm"
              autoComplete="new-password"
              required
              value={form.confirm}
              onChange={set('confirm')}
              className="rounded-xl"
              showLabel={t('auth.show')}
              hideLabel={t('auth.hide')}
            />
          </div>
          <Button type="submit" disabled={pending || !form.email || form.password.length < 10} className="rounded-xl">
            {pending && <Loader2 className="animate-spin" />} {t('auth.register.submit')}
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
