import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '@/app/i18n'
import { ThemeProvider } from '@/core/theme'
import LoginPage from './login'

function renderWith(response: Response) {
  vi.stubGlobal('fetch', vi.fn(async () => response))
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/login']}>
          <LoginPage />
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  )
}
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

afterEach(() => vi.unstubAllGlobals())

describe('LoginPage', () => {
  it('keeps the sign-up link and shows an error when the config request fails', async () => {
    renderWith(json(404, { detail: 'Not Found' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Not Found')
    expect(screen.getByRole('link', { name: 'Đăng ký' })).toHaveAttribute('href', '/register')
  })

  it('offers to create the admin account on first run', async () => {
    renderWith(json(200, { registration_open: true, has_users: false, mail_enabled: true, require_email_verification: false }))
    expect(await screen.findByRole('link', { name: /Tạo tài khoản quản trị/ })).toHaveAttribute('href', '/register')
  })

  it('hides sign-up only when the server says registration is closed', async () => {
    renderWith(json(200, { registration_open: false, has_users: true, mail_enabled: true, require_email_verification: false }))
    await screen.findByRole('button', { name: 'Đăng nhập' })
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByRole('link', { name: 'Đăng ký' })).toBeNull()
  })
})
