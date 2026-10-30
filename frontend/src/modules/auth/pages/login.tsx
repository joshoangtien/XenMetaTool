import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Loader2, RotateCcw, UserPlus } from 'lucide-react'
import { session } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { PasswordInput } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { useAuthConfig } from '../api'
import { AuthLayout, FormError, Notice } from '../components/auth-layout'
import { safeNext } from '../lib'

export default function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const { data: config, error: configError, refetch, isFetching } = useAuthConfig()
  // only hide sign-up when the server explicitly says it's closed — never because a request failed
  const canRegister = config?.registration_open !== false
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setPending(true)
    setError(null)
    try {
      await session.login(email, password, remember)
      navigate(safeNext(params.get('next')), { replace: true })
    } catch (err) {
      setError(describeError(err))
      setPassword('')
    } finally {
      setPending(false)
    }
  }

  return (
    <AuthLayout
      title={t('auth.login.heading')}
      subtitle={t('auth.login.sub')}
      footer={
        canRegister && (
          <>
            {t('auth.login.noAccount')}{' '}
            <Link to="/register" className="font-medium text-primary hover:underline">
              {t('auth.login.register')}
            </Link>
          </>
        )
      }
    >
      {configError && (
        <div role="alert" className="flex items-start justify-between gap-3 rounded-lg border border-warning/30 bg-warning/10 px-3 py-2 text-sm text-warning">
          <span>{t('auth.backendError', { error: describeError(configError) })}</span>
          <Button type="button" size="sm" variant="ghost" className="h-7 shrink-0" disabled={isFetching} onClick={() => void refetch()}>
            <RotateCcw className={isFetching ? 'animate-spin' : undefined} /> {t('auth.retry')}
          </Button>
        </div>
      )}
      {config && !config.has_users && (
        <div className="grid gap-3">
          <Notice>{t('auth.login.firstRun')}</Notice>
          <Button asChild className="rounded-xl">
            <Link to="/register">
              <UserPlus /> {t('auth.login.createAdmin')}
            </Link>
          </Button>
        </div>
      )}
      <form onSubmit={submit} className="grid gap-4" noValidate>
        <FormError message={error} />
        <div className="grid gap-2">
          <Label htmlFor="email">{t('auth.email')}</Label>
          <Input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} className="rounded-xl" />
        </div>
        <div className="grid gap-2">
          <div className="flex items-center justify-between">
            <Label htmlFor="password">{t('auth.password')}</Label>
            <Link to="/forgot-password" className="text-xs text-muted-foreground hover:text-foreground hover:underline">
              {t('auth.login.forgot')}
            </Link>
          </div>
          <PasswordInput
            id="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded-xl"
            showLabel={t('auth.show')}
            hideLabel={t('auth.hide')}
          />
        </div>
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <Checkbox checked={remember} onCheckedChange={(v) => setRemember(v === true)} />
          {t('auth.remember')}
        </label>
        <Button type="submit" disabled={pending || !email || !password} className="rounded-xl">
          {pending && <Loader2 className="animate-spin" />} {t('auth.login.submit')}
        </Button>
      </form>
    </AuthLayout>
  )
}
