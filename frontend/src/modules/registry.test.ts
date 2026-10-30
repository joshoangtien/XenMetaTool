import { describe, expect, it } from 'vitest'
import { coreMessages } from '@/core/i18n'
import { modules } from '@/modules'

/** Recursively collect dotted keys so locale shapes can be compared. */
function keys(obj: object, prefix = ''): string[] {
  return Object.entries(obj).flatMap(([k, v]) => (v && typeof v === 'object' ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`])).sort()
}

describe('module registry', () => {
  it('has unique ids and paths', () => {
    const ids = modules.map((m) => m.id)
    const paths = modules.map((m) => m.path)
    expect(new Set(ids).size).toBe(ids.length)
    expect(new Set(paths).size).toBe(paths.length)
  })

  it('module ids do not shadow core translation namespaces', () => {
    for (const m of modules) expect(Object.keys(coreMessages.vi)).not.toContain(m.id)
  })

  it.each(modules.map((m) => [m.id, m] as const))('%s: every locale has the same keys and a title', (_, m) => {
    const base = keys(m.i18n.vi)
    expect(base).toContain('title')
    expect(keys(m.i18n.en)).toEqual(base)
    expect(keys(m.i18n.zh)).toEqual(base)
  })

  it('core locales have the same keys', () => {
    const base = keys(coreMessages.vi)
    expect(keys(coreMessages.en)).toEqual(base)
    expect(keys(coreMessages.zh)).toEqual(base)
  })
})
