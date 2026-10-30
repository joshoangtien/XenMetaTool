import { afterEach, describe, expect, it, vi } from 'vitest'
import { openExternal } from './platform'

afterEach(() => vi.restoreAllMocks())

describe('openExternal', () => {
  it('opens http(s) links isolated from the app', () => {
    const open = vi.spyOn(window, 'open').mockImplementation(() => null)
    openExternal('https://chatgpt.com')
    expect(open).toHaveBeenCalledWith('https://chatgpt.com/', '_blank', 'noopener,noreferrer')
  })

  // eslint-disable-next-line no-script-url -- verifying it is blocked
  it.each(['javascript:alert(1)', 'file:///etc/passwd', 'data:text/html,x', 'not a url'])('refuses %s', (url) => {
    const open = vi.spyOn(window, 'open').mockImplementation(() => null)
    openExternal(url)
    expect(open).not.toHaveBeenCalled()
  })
})
