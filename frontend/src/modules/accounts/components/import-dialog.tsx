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
import { defaultColumns, fileFormatOf, importWrites, LINE_COLUMNS, lineCellCount } from '../lib'
import type { ImportPreview, ImportSource, OnDuplicate, Platform } from '../types'

const MAX_FILE_SIZE = 20_000_000 // same as the backend's limit

function Stat({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className="rounded-xl border p-2 text-center">
      <div className={`text-lg font-semibold tabular-nums ${tone ?? ''}`}>{value}</div>
      <div className="text-[11px] text-muted-foreground">{label}</div>
    </div>
  )
}

type Props = { platforms: Platform[]; initialPlatform: string; onClose: () => void }

/** Choose what to read → see what it would do → import. Nothing is written before the last step. */
export function ImportDialog({ platforms, initialPlatform, onClose }: Props) {
  const { t } = useTranslation()
  const { preview, importFile } = useAccountTransfer()
  const [mode, setMode] = useState<'lines' | 'file'>('lines')
  const [source, setSource] = useState<ImportSource | null>(null)
  const [result, setResult] = useState<ImportPreview | null>(null)
  const [onDuplicate, setOnDuplicate] = useState<OnDuplicate>('skip')
  // lines
  const [text, setText] = useState('')
  const [platform, setPlatform] = useState(platforms.some((p) => p.key === initialPlatform) ? initialPlatform : (platforms[0]?.key ?? ''))
  const [separator, setSeparator] = useState('|')
  const [columns, setColumns] = useState<string[]>(defaultColumns(4))

  const clear = () => {
    setSource(null)
    setResult(null)
  }

  const run = (next: ImportSource) =>
    preview.mutate(next, {
      onSuccess: (r) => {
        setSource(next)
        setResult(r)
      },
    })

  const read = async (e: ChangeEvent<HTMLInputElement>) => {
    const picked = e.target.files?.[0]
    clear()
    if (!picked) return
    if (picked.size > MAX_FILE_SIZE) {
      toast.error(t('accounts.transfer.tooBig'))
      return
    }
    const content = await picked.text()
    if (mode === 'file') run({ format: fileFormatOf(picked.name), content })
    else changeText(content)
  }

  const changeText = (value: string) => {
    clear()
    setText(value)
    // one column picker per cell of the longest of the first lines
    const cells = lineCellCount(value, separator)
    if (cells > columns.length) setColumns([...columns, ...defaultColumns(cells).slice(columns.length)])
  }

  const setColumn = (i: number, value: string) => {
    clear()
    setColumns(columns.map((c, n) => (n === i ? value : c)))
  }

  const writes = result ? importWrites(result, onDuplicate) : 0
  const overLimit = result?.limit != null && writes > result.limit

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto rounded-2xl sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t('accounts.transfer.importTitle')}</DialogTitle>
          <DialogDescription>{t('accounts.transfer.importHint')}</DialogDescription>
        </DialogHeader>

        <div className="grid gap-2">
          <Label htmlFor="i-mode">{t('accounts.transfer.mode')}</Label>
          <Select
            value={mode}
            onValueChange={(v) => {
              clear()
              setMode(v as 'lines' | 'file')
            }}
          >
            <SelectTrigger id="i-mode" className="w-full rounded-xl">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="lines">{t('accounts.transfer.modeLines')}</SelectItem>
              <SelectItem value="file">{t('accounts.transfer.modeFile')}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {mode === 'lines' && (
          <>
            <div className="grid grid-cols-[1fr_auto] gap-3">
              <div className="grid gap-2">
                <Label htmlFor="i-platform">{t('accounts.platform')}</Label>
                <Select
                  value={platform}
                  onValueChange={(v) => {
                    clear()
                    setPlatform(v)
                  }}
                >
                  <SelectTrigger id="i-platform" className="w-full rounded-xl">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {platforms.map((p) => (
                      <SelectItem key={p.key} value={p.key}>
                        {p.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="grid gap-2">
                <Label htmlFor="i-sep">{t('accounts.transfer.separator')}</Label>
                <Input
                  id="i-sep"
                  maxLength={3}
                  value={separator}
                  onChange={(e) => {
                    clear()
                    setSeparator(e.target.value)
                  }}
                  className="w-20 rounded-xl text-center font-mono"
                />
              </div>
            </div>
            <div className="grid gap-2">
              <Label htmlFor="i-text">{t('accounts.transfer.paste')}</Label>
              <textarea
                id="i-text"
                rows={5}
                spellCheck={false}
                autoComplete="off"
                placeholder="email|pass|2FA"
                value={text}
                onChange={(e) => changeText(e.target.value)}
                className="w-full rounded-xl border bg-transparent px-3 py-2 font-mono text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
            </div>
            <div className="grid gap-2">
              <Label>{t('accounts.transfer.columns')}</Label>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {columns.map((c, i) => (
                  <div key={i} className="flex items-center gap-1.5">
                    <span className="w-4 shrink-0 text-right text-[11px] text-muted-foreground tabular-nums">{i + 1}</span>
                    <Select value={c} onValueChange={(v) => setColumn(i, v)}>
                      <SelectTrigger aria-label={t('accounts.transfer.columnN', { n: i + 1 })} size="sm" className="w-full min-w-0 rounded-lg text-xs">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {LINE_COLUMNS.map((option) => (
                          <SelectItem key={option} value={option}>
                            {t(`accounts.column.${option}`)}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        <div className="grid gap-2">
          <Label htmlFor="i-file">{t('accounts.transfer.file')}</Label>
          <Input
            id="i-file"
            type="file"
            accept={mode === 'file' ? '.csv,.json,text/csv,application/json' : '.txt,.csv,text/plain'}
            onChange={(e) => void read(e)}
            className="rounded-xl"
          />
        </div>

        {mode === 'lines' && (
          <Button
            variant="outline"
            disabled={!text.trim() || !separator || !columns.includes('email') || preview.isPending}
            onClick={() => run({ format: 'lines', content: text, columns, separator, platform })}
          >
            {t('accounts.transfer.preview')}
          </Button>
        )}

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
            disabled={!source || writes === 0 || overLimit || importFile.isPending}
            onClick={() => source && importFile.mutate({ ...source, on_duplicate: onDuplicate }, { onSuccess: onClose })}
          >
            {importFile.isPending ? <Loader2 className="animate-spin" /> : <Upload />} {t('accounts.transfer.importCount', { writes })}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
