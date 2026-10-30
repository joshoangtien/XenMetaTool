import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Download, Loader2, TriangleAlert } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Label } from '@/shared/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import type { FileFormat } from '../types'

type Props = {
  count: number
  canExportSecrets: boolean
  pending: boolean
  onClose: () => void
  onSubmit: (format: FileFormat, includeSecrets: boolean) => void
}

export function ExportDialog({ count, canExportSecrets, pending, onClose, onSubmit }: Props) {
  const { t } = useTranslation()
  const [format, setFormat] = useState<FileFormat>('csv')
  const [secrets, setSecrets] = useState(false)

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t('accounts.transfer.exportTitle')}</DialogTitle>
          <DialogDescription>{t('accounts.transfer.exportCount', { count })}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-2">
          <Label htmlFor="e-format">{t('accounts.transfer.format')}</Label>
          <Select value={format} onValueChange={(v) => setFormat(v as FileFormat)}>
            <SelectTrigger id="e-format" className="w-full rounded-xl">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="csv">CSV</SelectItem>
              <SelectItem value="json">JSON</SelectItem>
              <SelectItem value="lines">{t('accounts.transfer.formatLines')}</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {canExportSecrets && (
          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={secrets} onCheckedChange={(v) => setSecrets(v === true)} />
            {t('accounts.transfer.includeSecrets')}
          </label>
        )}
        {secrets && (
          <div role="alert" className="flex gap-2 rounded-xl border border-warning/30 bg-warning/10 p-3 text-xs">
            <TriangleAlert className="size-4 shrink-0 text-warning" />
            {t('accounts.transfer.secretsWarning')}
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t('accounts.cancel')}
          </Button>
          <Button disabled={pending || count === 0} onClick={() => onSubmit(format, secrets)}>
            {pending ? <Loader2 className="animate-spin" /> : <Download />} {t('accounts.transfer.export')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
