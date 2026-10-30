import { useState, type ChangeEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Loader2, TriangleAlert, Upload } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { useAccountTransfer } from '../hooks'
import { fileFormatOf, importWrites } from '../lib'
import type { FileFormat, ImportPreview, OnDuplicate } from '../types'

const MAX_FILE_SIZE = 20_000_000 // same as the backend's limit

function Stat({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className="rounded-xl border p-2 text-center">
      <div className={`text-lg font-semibold tabular-nums ${tone ?? ''}`}>{value}</div>
      <div className="text-[11px] text-muted-foreground">{label}</div>
    </div>
  )
}

/** Choose a file → see what it would do → import. Nothing is written before the last step. */
export function ImportDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const { preview, importFile } = useAccountTransfer()
  const [file, setFile] = useState<{ format: FileFormat; content: string } | null>(null)
  const [result, setResult] = useState<ImportPreview | null>(null)
  const [onDuplicate, setOnDuplicate] = useState<OnDuplicate>('skip')

  const choose = async (e: ChangeEvent<HTMLInputElement>) => {
    const picked = e.target.files?.[0]
    setFile(null)
    setResult(null)
    if (!picked) return
    if (picked.size > MAX_FILE_SIZE) {
      toast.error(t('accounts.transfer.tooBig'))
      return
    }
    const next = { format: fileFormatOf(picked.name), content: await picked.text() }
    preview.mutate(next, {
      onSuccess: (r) => {
        setFile(next)
        setResult(r)
      },
    })
  }

  const writes = result ? importWrites(result, onDuplicate) : 0
  const overLimit = result?.limit != null && writes > result.limit

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('accounts.transfer.importTitle')}</DialogTitle>
          <DialogDescription>{t('accounts.transfer.importHint')}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-2">
          <Label htmlFor="i-file">{t('accounts.transfer.file')}</Label>
          <Input id="i-file" type="file" accept=".csv,.json,text/csv,application/json" onChange={(e) => void choose(e)} className="rounded-xl" />
        </div>

        {preview.isPending && <Loader2 className="mx-auto size-5 animate-spin text-muted-foreground" />}

        {result && (
          <div className="grid min-w-0 gap-3">
            <div className="grid grid-cols-3 gap-2">
              <Stat label={t('accounts.transfer.new')} value={result.new} tone="text-success" />
              <Stat label={t('accounts.transfer.duplicates')} value={result.duplicates} tone="text-warning" />
              <Stat label={t('accounts.transfer.invalid')} value={result.invalid} tone={result.invalid ? 'text-destructive' : undefined} />
            </div>

            {result.duplicates > 0 && (
              <div className="grid gap-2">
                <Label htmlFor="i-dup">{t('accounts.transfer.onDuplicate')}</Label>
                <Select value={onDuplicate} onValueChange={(v) => setOnDuplicate(v as OnDuplicate)}>
                  <SelectTrigger id="i-dup" className="w-full rounded-xl">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="skip">{t('accounts.transfer.skip')}</SelectItem>
                    <SelectItem value="update">{t('accounts.transfer.update')}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            )}

            {result.ignored_columns.length > 0 && (
              <p className="flex gap-2 text-xs text-warning">
                <TriangleAlert className="size-4 shrink-0" />
                {t('accounts.transfer.ignored', { columns: result.ignored_columns.join(', ') })}
              </p>
            )}

            {result.errors.length > 0 && (
              <ul className="max-h-36 overflow-auto rounded-xl border p-2 text-xs">
                {result.errors.map((e) => (
                  <li key={e.line} className="py-0.5 break-words">
                    <span className="font-medium">{t('accounts.transfer.line', { line: e.line })}</span> <span className="text-muted-foreground">{e.message}</span>
                  </li>
                ))}
              </ul>
            )}

            {overLimit && (
              <p role="alert" className="text-xs text-destructive">
                {t('accounts.transfer.overLimit', { limit: result.limit, writes })}
              </p>
            )}
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t('accounts.cancel')}
          </Button>
          <Button
            disabled={!file || writes === 0 || overLimit || importFile.isPending}
            onClick={() => file && importFile.mutate({ ...file, on_duplicate: onDuplicate }, { onSuccess: onClose })}
          >
            {importFile.isPending ? <Loader2 className="animate-spin" /> : <Upload />} {t('accounts.transfer.importCount', { writes })}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
