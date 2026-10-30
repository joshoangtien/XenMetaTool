import { useState } from 'react'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { useCan } from '@/core/auth'
import { item, PageHeader } from '@/shared/components'
import { Card } from '@/shared/components/ui/card'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { RolesTab } from './components/roles-tab'
import { UsersTab } from './components/users-tab'

const MotionCard = motion.create(Card)

export default function UsersPage() {
  const { t } = useTranslation()
  const can = useCan()
  const [tab, setTab] = useState<'users' | 'roles'>('users')
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader title={t('users.title')} description={t('users.subtitle')} />
      <MotionCard variants={item} className="gap-0 overflow-hidden rounded-2xl py-0 shadow-soft">
        {can('roles.read') && (
          <div className="border-b px-4 pt-3 pb-0">
            <Tabs value={tab} onValueChange={(v) => setTab(v as typeof tab)}>
              <TabsList className="mb-3 h-9">
                <TabsTrigger value="users" className="px-3 text-xs">
                  {t('users.tabUsers')}
                </TabsTrigger>
                <TabsTrigger value="roles" className="px-3 text-xs">
                  {t('users.tabRoles')}
                </TabsTrigger>
              </TabsList>
            </Tabs>
          </div>
        )}
        {tab === 'users' ? <UsersTab /> : <RolesTab />}
      </MotionCard>
    </div>
  )
}
