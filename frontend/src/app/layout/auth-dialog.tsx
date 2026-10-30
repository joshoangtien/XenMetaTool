import { useEffect, useState, type FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { KeyRound } from 'lucide-react'
import { isTauri } from '@/core/platform'
import { getToken, onUnauthorized, setToken } from '@/core/api'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'

/** Browser only: asks for the API token when the backend answers 401. Tauri gets its token from the shell. */
export function AuthDialog() {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [value, setValue] = useState('')
  const [invalid, setInvalid] = useState(false)

  useEffect(
    () =>
      onUnauthorized(() => {
        if (isTauri) return
        setInvalid(!!getToken())
        setOpen(true)
      }),
    [],
  )

  const submit = (e: FormEvent) => {
    e.preventDefault()
    setToken(value)
    setValue('')
    setOpen(false)
    void qc.invalidateQueries()
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <div className="mb-2 grid size-10 place-items-center rounded-xl bg-primary/10 text-primary">
              <KeyRound className="size-5" />
            </div>
            <DialogTitle>{t('auth.title')}</DialogTitle>
            <DialogDescription>{t('auth.desc')}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-2">
            <Label htmlFor="api-token">{t('auth.token')}</Label>
            <Input
              id="api-token"
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              aria-invalid={invalid}
              className="rounded-xl font-mono"
            />
            {invalid && <p className="text-xs text-destructive">{t('auth.invalid')}</p>}
          </div>
          <DialogFooter>
            <Button type="submit" disabled={!value.trim()}>
              {t('auth.submit')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
