import { useSearchParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/shared/components'
import { FilterTabs } from '@/modules/shop'
import { Broadcast } from './broadcast'
import { Coupons } from './coupons'
import { Events } from './events'
import { Game } from './game'
import { Rewards } from './rewards'

const TABS = ['events', 'game', 'rewards', 'coupons', 'broadcast'] as const
type Tab = (typeof TABS)[number]

export default function ShopMarketing() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const raw = params.get('tab')
  const tab: Tab = (TABS as readonly string[]).includes(raw ?? '') ? (raw as Tab) : 'events'

  return (
    <>
      <PageHeader title={t('shopMarketing.title')} description={t('shopMarketing.subtitle')} />
      <div className="mb-4">
        <FilterTabs<Tab> value={tab} onChange={(v) => setParams({ tab: v }, { replace: true })} options={TABS.map((v) => ({ value: v, label: t(`shop.marketing.tabs.${v}`) }))} />
      </div>
      {tab === 'events' && <Events />}
      {tab === 'game' && <Game />}
      {tab === 'rewards' && <Rewards />}
      {tab === 'coupons' && <Coupons />}
      {tab === 'broadcast' && <Broadcast />}
    </>
  )
}
