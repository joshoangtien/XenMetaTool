import { useState } from 'react'
import { useLocation } from 'react-router'
import { AnimatePresence, motion } from 'motion/react'
import { stagger } from '@/shared/components'
import { useMediaQuery } from '@/shared/hooks/use-media-query'
import { AuthDialog } from './layout/auth-dialog'
import { CommandMenu } from './layout/command-menu'
import { Header } from './layout/header'
import { Sidebar } from './layout/sidebar'
import { RealtimeBridge } from './realtime-bridge'
import { AppRoutes } from './routes'

const COLLAPSE_KEY = 'xenmeta.sidebar.collapsed'

function readCollapsed() {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === '1'
  } catch {
    return false
  }
}

export default function App() {
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [commandOpen, setCommandOpen] = useState(false)
  // narrow windows always get the icon rail so content never gets squeezed
  const narrow = useMediaQuery('(max-width: 767px)')

  const toggle = () =>
    setCollapsed((c) => {
      try {
        localStorage.setItem(COLLAPSE_KEY, c ? '0' : '1')
      } catch {
        /* storage unavailable */
      }
      return !c
    })

  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar collapsed={collapsed || narrow} onToggle={narrow ? undefined : toggle} />
      <div className="relative flex min-w-0 flex-1 flex-col">
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-aurora" />
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-80 bg-grid opacity-60" />
        <Header onSearch={() => setCommandOpen(true)} />
        <main className="relative flex-1 overflow-auto">
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              variants={stagger}
              initial="hidden"
              animate="show"
              exit={{ opacity: 0, y: -6, transition: { duration: 0.12 } }}
              className="flex min-h-full w-full flex-col p-4 sm:p-6"
            >
              <AppRoutes location={location} />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <CommandMenu open={commandOpen} onOpenChange={setCommandOpen} />
      <AuthDialog />
      <RealtimeBridge />
    </div>
  )
}
