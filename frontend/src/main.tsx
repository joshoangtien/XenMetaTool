import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { applyInitialTheme } from '@/core/theme'
import './app/i18n'
import App from './app/App'
import { Providers } from './app/providers'
import './index.css'

applyInitialTheme()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Providers>
      <App />
    </Providers>
  </StrictMode>,
)
