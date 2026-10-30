import { describe, expect, it } from 'vitest'
import { elapsed, emailDocument, filterCounts, filterMessages, parseSender } from './lib'
import type { MailMessage } from './types'

const msg = (p: Partial<MailMessage>): MailMessage => ({
  id: 'x',
  provider_id: '1',
  sender: 'a@b.c',
  subject: '',
  excerpt: '',
  received_at: '',
  read: false,
  starred: false,
  is_verification: false,
  code: null,
  ...p,
})

describe('mail lib', () => {
  it('formats elapsed time as minutes:seconds', () => {
    const start = new Date('2026-01-01T00:00:00Z').toISOString()
    expect(elapsed(start, Date.parse('2026-01-01T08:40:47Z'))).toBe('520:47')
    expect(elapsed(start, Date.parse('2025-12-31T00:00:00Z'))).toBe('0:00')
  })

  it('splits the sender into name and address', () => {
    expect(parseSender('"Acme Inc" <no-reply@acme.io>')).toEqual({ name: 'Acme Inc', email: 'no-reply@acme.io' })
    expect(parseSender('<no-reply@acme.io>')).toEqual({ name: 'no-reply@acme.io', email: 'no-reply@acme.io' })
    expect(parseSender('no-reply@acme.io')).toEqual({ name: 'no-reply@acme.io', email: '' })
  })

  it('filters and counts', () => {
    const list = [msg({ id: '1', subject: 'Verify', is_verification: true }), msg({ id: '2', read: true, starred: true, sender: 'news@shop.io' })]
    expect(filterCounts(list)).toEqual({ all: 2, unread: 1, starred: 1, verification: 1 })
    expect(filterMessages(list, 'all', 'SHOP').map((m) => m.id)).toEqual(['2'])
    expect(filterMessages(list, 'verification', '').map((m) => m.id)).toEqual(['1'])
  })

  it('builds a locked-down document for untrusted HTML', () => {
    const doc = emailDocument('<meta http-equiv="refresh" content="0;url=https://evil.example"><base href="https://evil.example/"><p>hi</p>')
    expect(doc).toContain("default-src 'none'")
    expect(doc).not.toContain('evil.example')
    expect(doc).toContain('<p>hi</p>')
  })

  it('keeps line breaks in plain text mail and escapes it', () => {
    const doc = emailDocument('Hello\n1 < 2 & 3')
    expect(doc).toContain('<pre>Hello\n1 &lt; 2 &amp; 3</pre>')
    expect(emailDocument('<p><b>bold</b></p>')).toContain('<p><b>bold</b></p>')
  })
})
