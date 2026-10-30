import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import { CheckCircle2, Loader2, XCircle } from 'lucide-react'
import { session } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { authApi } from '../api'
import { AuthLayout } from '../components/auth-layout'

export default function VerifyEmailPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [state, setState] = useState<{ status: 'working' | 'done' | 'failed'; error?: string }>({ status: token ? 'working' : 'failed' })
  const started = useRef(false)

  useEffect(() => {
    if (!token || started.current) return
    started.current = true // StrictMode runs effects twice; the token is single-use
    authApi
      .verify(token)
      .then(() => {
        setState({ status: 'done' })
        void session.reloadUser()
      })
      .catch((e) => setState({ status: 'failed', error: describeError(e) }))
  }, [token])

  return (
    <AuthLayout
      title={t('auth.verify.heading')}
      footer={
        <Link to="/" className="font-medium text-primary hover:underline">
          {t('auth.back')}
        </Link>
      }
    >
      <div className="flex flex-col items-center gap-3 py-2 text-center text-sm">
        {state.status === 'working' && <Loader2 className="size-8 animate-spin text-muted-foreground" />}
        {state.status === 'done' && <CheckCircle2 className="size-10 text-success" />}
        {state.status === 'failed' && <XCircle className="size-10 text-destructive" />}
        <p>{t(`auth.verify.${state.status}`)}</p>
        {state.error && <p className="text-muted-foreground">{state.error}</p>}
      </div>
    </AuthLayout>
  )
}
