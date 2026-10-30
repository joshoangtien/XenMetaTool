import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ErrorBoundary } from './error-boundary'

let shouldThrow = true
function Bomb() {
  if (shouldThrow) throw new Error('boom')
  return <p>recovered</p>
}

describe('ErrorBoundary', () => {
  it('shows the fallback instead of crashing, and can reset', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    render(
      <ErrorBoundary fallback={(reset, e) => <button onClick={reset}>retry {e.message}</button>}>
        <Bomb />
      </ErrorBoundary>,
    )
    expect(screen.getByRole('button', { name: 'retry boom' })).toBeInTheDocument()
    shouldThrow = false
    await userEvent.click(screen.getByRole('button'))
    expect(screen.getByText('recovered')).toBeInTheDocument()
  })
})
