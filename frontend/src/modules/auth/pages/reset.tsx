import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Loader2 } from 'lucide-react'
import { describeError } from '@/core/i18n/errors'
import { PasswordInput } from '@/shared/components'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { authApi } from '../api'
import { AuthLayout, FormError } from '../components/auth-layout'

export default function ResetPasswordPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const linkToken = params.get('token') ?? ''
  const [token, setToken] = useState(linkToken)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (password !== confirm) return setError(t('auth.mismatch'))
    setPending(true)
    setError(null)
    try {
      await authApi.reset(token.trim(), password)
      toast.success(t('auth.reset.done'))
      navigate('/login', { replace: true })
    } catch (err) {
      setError(describeError(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <AuthLayout
      title={t('auth.reset.heading')}
      subtitle={t('auth.reset.sub')}
      footer={
        <Link to="/login" className="font-medium text-primary hover:underline">
          {t('auth.back')}
        </Link>
      }
    >
      <form onSubmit={submit} className="grid gap-4" noValidate>
        <FormError message={error} />
        {!linkToken && (
          <div className="grid gap-2">
            <Label htmlFor="token">{t('auth.reset.code')}</Label>
            <Input id="token" autoComplete="one-time-code" spellCheck={false} value={token} onChange={(e) => setToken(e.target.value)} className="rounded-xl font-mono text-xs" />
            <p className="text-xs text-muted-foreground">{t('auth.reset.codeHint')}</p>
          </div>
        )}
        <div className="grid gap-2">
          <Label htmlFor="password">{t('auth.newPassword')}</Label>
          <PasswordInput
            id="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded-xl"
            showLabel={t('auth.show')}
            hideLabel={t('auth.hide')}
          />
          <p className="text-xs text-muted-foreground">{t('auth.passwordHint')}</p>
        </div>
        <div className="grid gap-2">
          <Label htmlFor="confirm">{t('auth.confirmPassword')}</Label>
          <PasswordInput
            id="confirm"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            className="rounded-xl"
            showLabel={t('auth.show')}
            hideLabel={t('auth.hide')}
          />
        </div>
        <Button type="submit" disabled={pending || !token || password.length < 10} className="rounded-xl">
          {pending && <Loader2 className="animate-spin" />} {t('auth.reset.submit')}
        </Button>
      </form>
    </AuthLayout>
  )
}
