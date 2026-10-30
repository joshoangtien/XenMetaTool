import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Ban, KeyRound, Plus } from 'lucide-react'
import { useCan } from '@/core/auth'
import { describeError } from '@/core/i18n/errors'
import { dateTime } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { EmptyState, item, PageHeader, PlanBadge } from '@/shared/components'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/shared/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { licensesApi, type GenerateBody, type KeyStatus, type LicenseKeyRow } from './api'
import { GenerateDialog, KeysResultDialog } from './dialogs'

const MotionCard = motion.create(Card)
const STATUS_STYLE: Record<KeyStatus, string> = {
  active: 'border-success/25 bg-success/10 text-success',
  used: 'border-border bg-muted text-muted-foreground',
  expired: 'border-warning/25 bg-warning/10 text-warning',
  revoked: 'border-destructive/25 bg-destructive/10 text-destructive',
}
const FILTERS = ['', 'active', 'used', 'revoked'] as const
const FILTER_LABEL = { '': 'filterAll', active: 'filterActive', used: 'filterUsed', revoked: 'filterRevoked' } as const

export default function LicensesPage() {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const can = useCan()
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('')
  const [generating, setGenerating] = useState(false)
  const [created, setCreated] = useState<string[] | null>(null)
  const list = useQuery({ queryKey: ['licenses', filter], queryFn: () => licensesApi.list(filter) })
  const plans = useQuery({ queryKey: ['licenses', 'plans'], queryFn: licensesApi.plans, staleTime: Infinity })
  const onError = (e: unknown) => toast.error(describeError(e))
  const refresh = () => qc.invalidateQueries({ queryKey: ['licenses'] })

  const generate = useMutation({
    mutationFn: (b: GenerateBody) => licensesApi.generate(b),
    onSuccess: (r) => {
      setGenerating(false)
      setCreated(r.keys)
      void refresh()
    },
    onError,
  })
  const revoke = useMutation({
    mutationFn: (k: LicenseKeyRow) => licensesApi.revoke(k.id),
    onSuccess: () => {
      toast.success(t('licenses.revoked'))
      void refresh()
    },
    onError,
  })
  const planLabel = (id: string) => (i18n.exists(`plans.${id}`) ? t(`plans.${id}` as 'plans.pro') : id)
  const rows = list.data?.items ?? []

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader
        title={t('licenses.title')}
        description={t('licenses.subtitle')}
        actions={
          can('licenses.write') && (
            <Button onClick={() => setGenerating(true)} disabled={!plans.data} className="rounded-xl shadow-md shadow-primary/25">
              <Plus /> {t('licenses.generate')}
            </Button>
          )
        }
      />
      <MotionCard variants={item} className="gap-0 overflow-hidden rounded-2xl py-0 shadow-soft">
        <div className="border-b px-4 py-3">
          <Tabs value={filter} onValueChange={(v) => setFilter(v as typeof filter)}>
            <TabsList className="h-9">
              {FILTERS.map((f) => (
                <TabsTrigger key={f || 'all'} value={f} className="px-3 text-xs">
                  {t(`licenses.${FILTER_LABEL[f]}`)}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
        </div>
        {list.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-11 w-full rounded-lg" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <EmptyState icon={KeyRound} title={t('licenses.empty')} />
        ) : (
          <Table>
            <TableHeader className="bg-muted/40">
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-4">{t('licenses.colKey')}</TableHead>
                <TableHead>{t('licenses.colPlan')}</TableHead>
                <TableHead>{t('licenses.colDuration')}</TableHead>
                <TableHead>{t('licenses.colUses')}</TableHead>
                <TableHead>{t('licenses.colStatus')}</TableHead>
                <TableHead>{t('licenses.colNote')}</TableHead>
                <TableHead>{t('licenses.colCreated')}</TableHead>
                <TableHead className="pr-4" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((k) => (
                <TableRow key={k.id}>
                  <TableCell className="pl-4 font-mono text-xs">{k.display}</TableCell>
                  <TableCell>
                    <PlanBadge plan={k.plan} label={planLabel(k.plan)} />
                  </TableCell>
                  <TableCell className="text-xs">{k.duration_days ? t('licenses.days', { count: k.duration_days }) : t('licenses.lifetime')}</TableCell>
                  <TableCell className="text-xs tabular-nums">
                    {k.uses} / {k.max_uses}
                  </TableCell>
                  <TableCell>
                    <Badge variant="outline" className={cn(STATUS_STYLE[k.status])}>
                      {t(`licenses.status.${k.status}`)}
                    </Badge>
                  </TableCell>
                  <TableCell className="max-w-48 truncate text-xs text-muted-foreground" title={k.note}>
                    {k.note}
                  </TableCell>
                  <TableCell className="text-xs whitespace-nowrap text-muted-foreground">{dateTime(k.created_at, i18n.language)}</TableCell>
                  <TableCell className="pr-4 text-right">
                    {can('licenses.write') && k.status === 'active' && (
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                        onClick={() => window.confirm(t('licenses.revokeConfirm', { key: k.display })) && revoke.mutate(k)}
                      >
                        <Ban /> {t('licenses.revoke')}
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </MotionCard>
      {generating && plans.data && <GenerateDialog plans={plans.data} pending={generate.isPending} onClose={() => setGenerating(false)} onSubmit={(b) => generate.mutate(b)} />}
      {created && <KeysResultDialog keys={created} onClose={() => setCreated(null)} />}
    </div>
  )
}
