import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Database, Download, Trash2 } from 'lucide-react'
import { useCan } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { saveFile } from '@/core/platform'
import { Button } from '@/shared/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/shared/components/ui/dropdown-menu'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { EmptyState } from '@/shared/components'
import { dateTime } from '@/shared/lib/format'
import { workflowsApi } from '../api'
import { useClearRecords, useRecords } from '../hooks'

const show = (v: unknown) => (v === null || v === undefined ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v))
const slug = (s: string) => s.replace(/[^\w-]+/g, '_') || 'workflow'

/** Rows that "Lưu dữ liệu" steps stored for this workflow, newest first. */
export function RecordsPanel({ workflowId, name, active }: { workflowId: string; name: string; active: boolean }) {
  const { t, i18n } = useTranslation()
  const can = useCan()
  const { data, isPending } = useRecords(workflowId, active)
  const clear = useClearRecords()

  const download = async (make: Promise<Blob>, ext: string) => {
    try {
      await saveFile(await make, `${slug(name)}-data.${ext}`)
    } catch (e) {
      toast.error(t('common.error'), { description: describeError(e) })
    }
  }
  const exportCsv = () => download(workflowsApi.exportRecords(workflowId), 'csv')
  const exportTxt = (cols: string[]) => download(workflowsApi.exportRecordsTxt(workflowId, cols), 'txt')

  if (isPending) return <Skeleton className="h-40 rounded-xl" />
  if (!data || data.total === 0)
    return <EmptyState icon={Database} title={t('workflows.records.empty')} hint={t('workflows.records.emptyHint')} />

  const hasCreds = data.columns.includes('email') && data.columns.includes('password')

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1.5">
        <span className="text-xs text-muted-foreground">{t('workflows.records.total', { count: data.total })}</span>
        <Button size="sm" variant="outline" className="ml-auto h-7 text-xs" onClick={() => void exportCsv()}>
          <Download /> CSV
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button size="sm" variant="outline" className="h-7 text-xs">
              <Download /> TXT
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            {hasCreds && (
              <DropdownMenuItem className="font-mono text-xs" onSelect={() => void exportTxt(['email', 'password'])}>
                email|password
              </DropdownMenuItem>
            )}
            <DropdownMenuItem className="font-mono text-xs" onSelect={() => void exportTxt(data.columns)}>
              {data.columns.join('|')}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        {can('workflows.write') && (
          <Button
            size="icon-sm"
            variant="ghost"
            className="text-destructive hover:bg-destructive/10 hover:text-destructive"
            aria-label={t('workflows.records.clear')}
            title={t('workflows.records.clear')}
            onClick={() => window.confirm(t('workflows.records.confirmClear', { count: data.total })) && clear.mutate(workflowId)}
          >
            <Trash2 />
          </Button>
        )}
      </div>
      <div className="max-h-[calc(100vh-20rem)] overflow-auto rounded-lg border">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-muted">
            <tr>
              <th className="px-2 py-1.5 text-left font-medium">#</th>
              {data.columns.map((c) => (
                <th key={c} className="px-2 py-1.5 text-left font-medium whitespace-nowrap">
                  {c}
                </th>
              ))}
              <th className="px-2 py-1.5 text-left font-medium whitespace-nowrap">{t('workflows.records.savedAt')}</th>
            </tr>
          </thead>
          <tbody>
            {data.rows.map((r) => (
              <tr key={r.id} className="border-t align-top">
                <td className="px-2 py-1 text-muted-foreground tabular-nums">{r.id}</td>
                {data.columns.map((c) => (
                  <td key={c} className="max-w-[180px] truncate px-2 py-1 font-mono" title={show(r.data[c])}>
                    {show(r.data[c])}
                  </td>
                ))}
                <td className="px-2 py-1 whitespace-nowrap text-muted-foreground">{dateTime(r.created_at, i18n.language)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.total > data.rows.length && <p className="text-[11px] text-muted-foreground">{t('workflows.records.more', { shown: data.rows.length })}</p>}
    </div>
  )
}
