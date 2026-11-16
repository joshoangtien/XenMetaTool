import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'

export type Theme = 'light' | 'dark' | 'system'
type Resolved = 'light' | 'dark'

const STORAGE_KEY = 'xenmeta.theme'
const media = () => window.matchMedia('(prefers-color-scheme: dark)')

function readStored(): Theme {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    if (v === 'light' || v === 'dark' || v === 'system') return v
  } catch {
    /* storage unavailable */
  }
  return 'dark' // giao diện "Shop Control" mặc định nền tối; người dùng vẫn chọn sáng/theo hệ thống được
}

function apply(resolved: Resolved, animate: boolean) {
  const root = document.documentElement
  if (animate) root.classList.add('theme-transition')
  root.classList.toggle('dark', resolved === 'dark')
  if (animate) setTimeout(() => root.classList.remove('theme-transition'), 350)
}

const Ctx = createContext<{ theme: Theme; resolved: Resolved; setTheme: (t: Theme) => void } | null>(null)

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(readStored)
  const [system, setSystem] = useState<Resolved>(() => (media().matches ? 'dark' : 'light'))
  const resolved = theme === 'system' ? system : theme

  // follow OS changes while in "system" mode
  useEffect(() => {
    const m = media()
    const onChange = () => setSystem(m.matches ? 'dark' : 'light')
    m.addEventListener('change', onChange)
    return () => m.removeEventListener('change', onChange)
  }, [])

  useEffect(() => apply(resolved, true), [resolved])

  const setTheme = useCallback((t: Theme) => {
    setThemeState(t)
    try {
      localStorage.setItem(STORAGE_KEY, t)
    } catch {
      /* storage unavailable */
    }
  }, [])

  return <Ctx.Provider value={{ theme, resolved, setTheme }}>{children}</Ctx.Provider>
}

export function useTheme() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useTheme must be used inside ThemeProvider')
  return ctx
}

/** Run before React renders so the first paint already has the right theme. */
export function applyInitialTheme() {
  const t = readStored()
  apply(t === 'system' ? (media().matches ? 'dark' : 'light') : t, false)
}
