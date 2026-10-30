import { describe, expect, it } from 'vitest'
import { safeNext } from './lib'

describe('safeNext', () => {
  it.each([
    ['/accounts', '/accounts'],
    [null, '/'],
    ['https://evil.example', '/'],
    ['//evil.example', '/'],
    // eslint-disable-next-line no-script-url -- verifying it is rejected
    ['javascript:alert(1)', '/'],
  ])('%s → %s', (input, expected) => expect(safeNext(input)).toBe(expected))
})
