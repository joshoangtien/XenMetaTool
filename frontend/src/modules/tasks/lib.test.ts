import { describe, expect, it } from 'vitest'
import { mergeLines, upsertTask } from './lib'
import type { Task } from './types'

const l = (seq: number) => ({ seq, line: `line ${seq}` })

describe('mergeLines', () => {
  it('appends in-order live lines', () => {
    expect(mergeLines([l(1), l(2)], [l(3)]).map((x) => x.seq)).toEqual([1, 2, 3])
  })

  it('dedupes and sorts when history and live events overlap', () => {
    expect(mergeLines([l(3), l(4)], [l(1), l(2), l(3)]).map((x) => x.seq)).toEqual([1, 2, 3, 4])
  })

  it('returns the same array when nothing is incoming', () => {
    const cur = [l(1)]
    expect(mergeLines(cur, [])).toBe(cur)
  })
})

describe('upsertTask', () => {
  const t = (id: string, progress = 0) => ({ id, progress }) as Task

  it('prepends new tasks and replaces existing ones in place', () => {
    const list = [t('b'), t('a')]
    expect(upsertTask(list, t('c')).map((x) => x.id)).toEqual(['c', 'b', 'a'])
    expect(upsertTask(list, t('a', 50))[1].progress).toBe(50)
  })
})
