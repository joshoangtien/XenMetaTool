import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router'
import { MotionConfig } from 'motion/react'
import { ThemeProvider, applyInitialTheme } from '@/lib/theme'
import { TooltipProvider } from '@/components/ui/tooltip'
import { Toaster } from '@/components/ui/sonner'
import '@/i18n'
import App from './App'
import './index.css'

applyInitialTheme()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      {/* honour the OS "reduce motion" setting everywhere */}
      <MotionConfig reducedMotion="user">
        <TooltipProvider delayDuration={200}>
          <HashRouter>
            <App />
          </HashRouter>
          <Toaster position="bottom-right" richColors={false} />
        </TooltipProvider>
      </MotionConfig>
    </ThemeProvider>
  </StrictMode>,
)
