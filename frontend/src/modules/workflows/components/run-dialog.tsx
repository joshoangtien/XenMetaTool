import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Loader2, Play } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { Label } from '@/shared/components/ui/label'
import { Switch } from '@/shared/components/ui/switch'
import { parseInput, repeatOf } from '../lib'
import type { RunOptions, WfNode } from '../types'

/** Input data and how many times to run the whole workflow. Starts from the trigger's own repeat settings. */
export function RunDialog({
  open,
  onOpenChange,
  trigger,
  saveFirst,
  pending,
  onRun,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  trigger?: WfNode
  saveFirst: boolean
  pending: boolean
  onRun: (options: RunOptions) => void
}) {
  const { t } = useTranslation()
  const defaults = repeatOf(trigger)
  const [input, setInput] = useState('{\n  \n}')
  const [times, setTimes] = useState(String(defaults.repeat || 1))
  const [forever, setForever] = useState(defaults.repeat === 0)
  const [interval, setIntervalValue] = useState(String(defaults.interval))
  const [keepGoing, setKeepGoing] = useState(defaults.continue_on_error)

  const count = Math.max(1, Math.min(1_000_000, Math.floor(Number(times) || 1)))
  const repeat = forever ? 0 : count
  const submit = () =>
    onRun({ input: parseInput(input), repeat, interval: Math.max(0, Math.min(86400, Number(interval) || 0)), continue_on_error: keepGoing })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('workflows.runDialog.title')}</DialogTitle>
          <DialogDescription>{t('workflows.runDialog.desc', { ref: '{{ trigger.name }}' })}</DialogDescription>
        </DialogHeader>
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          spellCheck={false}
          aria-label={t('workflows.runDialog.input')}
          className="min-h-[110px] w-full rounded-md border border-input bg-transparent p-3 font-mono text-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30"
        />
        <div className="space-y-3 rounded-xl border p-3">
          <div className="text-sm font-medium">{t('workflows.runDialog.repeatTitle')}</div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="wf-run-times" className="text-xs">
                {t('workflows.runDialog.times')}
              </Label>
              <Input id="wf-run-times" inputMode="numeric" value={forever ? '∞' : times} disabled={forever} onChange={(e) => setTimes(e.target.value)} className="h-8" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="wf-run-interval" className="text-xs">
                {t('workflows.runDialog.interval')}
              </Label>
              <Input id="wf-run-interval" inputMode="decimal" value={interval} disabled={repeat === 1} onChange={(e) => setIntervalValue(e.target.value)} className="h-8" />
            </div>
          </div>
          <Label className="flex items-center gap-2 text-xs font-normal">
            <Checkbox checked={forever} onCheckedChange={(v) => setForever(v === true)} />
            {t('workflows.runDialog.forever')}
          </Label>
          {repeat !== 1 && (
            <Label className="flex items-center gap-2 text-xs font-normal">
              <Switch checked={keepGoing} onCheckedChange={setKeepGoing} />
              {t('workflows.runDialog.keepGoing')}
            </Label>
          )}
          <p className="text-[11px] text-muted-foreground">{t('workflows.runDialog.repeatHint', { ref: '{{ iteration }}' })}</p>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('workflows.cancel')}
          </Button>
          <Button onClick={submit} disabled={pending}>
            {pending ? <Loader2 className="animate-spin" /> : <Play />} {saveFirst ? t('workflows.runDialog.saveAndRun') : t('workflows.run')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
