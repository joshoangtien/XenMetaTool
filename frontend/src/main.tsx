import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { applyInitialTheme } from '@/core/theme'
import './app/i18n'
import App from './app/App'
import { AuthGate } from './app/auth-gate'
import { Providers } from './app/providers'
import './index.css'

applyInitialTheme()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Providers>
      <AuthGate>
        <App />
      </AuthGate>
    </Providers>
  </StrictMode>,
)
