import { useState } from 'react'
import { Route, Routes, useLocation } from 'react-router'
import { AnimatePresence, motion } from 'motion/react'
import { Sidebar } from '@/components/app/sidebar'
import { Header } from '@/components/app/header'
import { CommandMenu } from '@/components/app/command-menu'
import { stagger } from '@/components/app/shared'
import Dashboard from '@/pages/dashboard'
import Tasks from '@/pages/tasks'
import AccountsPage from '@/pages/accounts'
import SettingsPage from '@/pages/settings'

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
      <Sidebar collapsed={collapsed} onToggle={toggle} />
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
              className="flex min-h-full w-full flex-col p-6"
            >
              <Routes location={location}>
                <Route path="/" element={<Dashboard />} />
                <Route path="/accounts" element={<AccountsPage />} />
                <Route path="/tasks" element={<Tasks />} />
                <Route path="/settings" element={<SettingsPage />} />
              </Routes>
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <CommandMenu open={commandOpen} onOpenChange={setCommandOpen} />
    </div>
  )
}
