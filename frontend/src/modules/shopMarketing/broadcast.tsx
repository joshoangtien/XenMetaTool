import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Send } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { SectionCard, shopApi, Textarea, useConfirm, useShopMutation } from '@/modules/shop'

const MAX = 3500

export function Broadcast() {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  const [confirm, confirmUi] = useConfirm()
  const send = useShopMutation(() => shopApi.broadcast(text), { success: (r) => t('shop.marketing.sending', { count: r.queued }), onSuccess: () => setText('') })

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
      <SectionCard
        title={t('shop.marketing.content')}
        actions={
          <Button
            size="sm"
            disabled={!text.trim() || send.isPending}
            onClick={async () => {
              if (await confirm({ title: t('shop.marketing.sendTitle'), message: t('shop.marketing.sendMsg'), confirmText: t('shop.common.send') })) send.mutate(undefined)
            }}
          >
            <Send /> {t('shop.common.send')}
          </Button>
        }
        bodyClassName="grid gap-2 p-4"
      >
        <Textarea className="min-h-60" maxLength={MAX} placeholder={t('shop.marketing.broadcastPlaceholder')} value={text} onChange={(e) => setText(e.target.value)} />
        <div className="flex flex-wrap justify-between gap-2 text-xs text-muted-foreground">
          <span>{t('shop.marketing.broadcastHint')}</span>
          <span className="tabular-nums">
            {text.length} / {MAX}
          </span>
        </div>
      </SectionCard>
      <SectionCard title={t('shop.marketing.preview')} bodyClassName="p-4">
        <div className="max-w-sm rounded-2xl rounded-bl-sm border bg-muted/40 px-4 py-3 text-sm whitespace-pre-wrap">{text || '…'}</div>
      </SectionCard>
      {confirmUi}
    </div>
  )
}
