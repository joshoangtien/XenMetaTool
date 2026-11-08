import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import vm from 'node:vm'
import { describe, expect, it } from 'vitest'

/** The desktop app freezes Object.prototype (Tauri `freezePrototype`). d3-color, under React Flow, used to assign
 *  `prototype.constructor` when it loads, which throws then and broke the whole Workflows screen. We patch it
 *  (`patches/d3-color@*.patch`); this loads the installed copy in a frozen realm so an update can't undo that silently. */
function resolveThrough(chain: string[]): string {
  let req = createRequire(import.meta.url)
  let path = ''
  for (const name of chain) {
    path = req.resolve(name)
    req = createRequire(path)
  }
  return path
}

describe('React Flow dependencies with a frozen Object.prototype', () => {
  it('d3-color loads and works', () => {
    const file = resolveThrough(['@xyflow/react', '@xyflow/system', 'd3-interpolate', 'd3-color'])
    const code = readFileSync(file, 'utf8').replace(/^export\s*\{[^}]*\};?\s*$/m, '')
    const result = vm.runInNewContext(`"use strict"; Object.freeze(Object.prototype); ${code}; rgb(10, 20, 30).brighter(0).toString()`)
    expect(result).toBe('rgb(10, 20, 30)')
  })
})
