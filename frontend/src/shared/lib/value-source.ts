/** Global Random | Custom value source — mirror of backend `app.services.value_source`. */

export const VALUE_KINDS = [
  'text',
  'number',
  'email',
  'username',
  'name',
  'phone',
  'password',
  'uuid',
  'date',
  'pick',
  'url',
] as const

export type ValueKind = (typeof VALUE_KINDS)[number]
export type ValueStyle = 'meaningful' | 'gibberish'
export type ValueJoin = 'adjacent' | 'spaced'

export type Charset = {
  lower: boolean
  upper: boolean
  digits: boolean
  special: boolean
  icons: boolean
}

export type RandomSpec = {
  mode: 'random'
  kind: ValueKind
  style: ValueStyle
  join: ValueJoin
  length?: number | null
  charset?: Charset | null
  option?: string
}

export type CustomSpec = { mode: 'custom'; value: string }

export type ValueSource = string | CustomSpec | RandomSpec

const WORDS = ['cool', 'fox', 'blue', 'river', 'nova', 'pixel', 'cloud', 'maple', 'orbit', 'swift', 'amber', 'cedar', 'lotus', 'spark', 'wave'] as const
const FIRST = ['An', 'Bình', 'Chi', 'Dũng', 'Giang', 'Hà', 'Khánh', 'Linh', 'Minh', 'Nam', 'Phương', 'Quân', 'Thảo', 'Vy'] as const
const LAST = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Phan', 'Vũ', 'Đặng', 'Bùi', 'Đỗ', 'Hồ', 'Ngô', 'Dương', 'Lý'] as const
const TLDS = ['com', 'net', 'io', 'app', 'dev'] as const
const ICONS = '★✦◆●▲■♦♥☀☁⚡❄✿❖◉◈'
const SPECIAL = '!@#$%^&*'

export const DEFAULT_CHARSET: Charset = { lower: true, upper: false, digits: true, special: false, icons: false }
export const PASSWORD_CHARSET: Charset = { lower: true, upper: true, digits: true, special: true, icons: false }

export function defaultRandom(kind: ValueKind = 'text'): RandomSpec {
  return {
    mode: 'random',
    kind,
    style: kind === 'name' || kind === 'url' ? 'meaningful' : 'gibberish',
    join: kind === 'name' ? 'spaced' : 'adjacent',
    length: kind === 'password' ? 14 : kind === 'username' ? 10 : 8,
    charset: kind === 'password' ? { ...PASSWORD_CHARSET } : { ...DEFAULT_CHARSET },
    option: '',
  }
}

export function asValueSource(raw: unknown): ValueSource {
  if (typeof raw === 'string') return raw
  if (raw && typeof raw === 'object' && !Array.isArray(raw)) {
    const o = raw as Record<string, unknown>
    if (o.mode === 'random' && typeof o.kind === 'string') {
      return {
        mode: 'random',
        kind: (VALUE_KINDS as readonly string[]).includes(o.kind) ? (o.kind as ValueKind) : 'text',
        style: o.style === 'meaningful' ? 'meaningful' : 'gibberish',
        join: o.join === 'spaced' ? 'spaced' : 'adjacent',
        length: typeof o.length === 'number' ? o.length : null,
        charset: o.charset && typeof o.charset === 'object' ? { ...DEFAULT_CHARSET, ...(o.charset as Charset) } : null,
        option: typeof o.option === 'string' ? o.option : '',
      }
    }
    if (o.mode === 'custom') return { mode: 'custom', value: String(o.value ?? '') }
  }
  if (raw === undefined || raw === null) return ''
  return typeof raw === 'string' ? raw : JSON.stringify(raw)
}

export function customText(src: ValueSource): string {
  if (typeof src === 'string') return src
  if (src.mode === 'custom') return src.value
  return ''
}

export function isRandom(src: ValueSource): src is RandomSpec {
  return typeof src === 'object' && src.mode === 'random'
}

function pick<T>(arr: readonly T[]): T {
  return arr[Math.floor(Math.random() * arr.length)]!
}

function pools(c: Charset | null | undefined, password = false): string[] {
  const x = c ?? (password ? PASSWORD_CHARSET : DEFAULT_CHARSET)
  const out: string[] = []
  if (x.lower) out.push('abcdefghijklmnopqrstuvwxyz')
  if (x.upper) out.push('ABCDEFGHIJKLMNOPQRSTUVWXYZ')
  if (x.digits) out.push('0123456789')
  if (x.special) out.push(SPECIAL)
  if (x.icons) out.push(ICONS)
  return out.length ? out : ['abcdefghijklmnopqrstuvwxyz0123456789']
}

function fromPools(ps: string[], n: number): string {
  const all = ps.join('')
  const chars: string[] = ps.map((p) => p[Math.floor(Math.random() * p.length)]!)
  while (chars.length < Math.max(ps.length, n)) chars.push(all[Math.floor(Math.random() * all.length)]!)
  for (let i = chars.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[chars[i], chars[j]] = [chars[j]!, chars[i]!]
  }
  return chars.join('')
}

function len(raw: unknown, fallback: number): number {
  const n = typeof raw === 'number' ? raw : Number(raw)
  return Number.isFinite(n) ? Math.max(1, Math.min(256, n)) : fallback
}

function slug(s: string): string {
  return s
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/đ/g, 'd')
    .replace(/[^a-z0-9]/g, '')
}

function joinParts(parts: string[], join: ValueJoin, sep = ' '): string {
  return join === 'spaced' ? parts.join(sep) : parts.join('')
}

/** Client-side preview — same rules as the backend, not a security boundary. */
export function previewRandom(spec: RandomSpec): string {
  const { kind, style, join } = spec
  const option = spec.option ?? ''
  const charset = spec.charset

  if (kind === 'password') return fromPools(pools(charset, true), len(spec.length ?? (Number(option) || 14), 14))
  if (kind === 'uuid') return crypto.randomUUID()
  if (kind === 'phone') return `0${pick(['3', '5', '7', '8', '9'])}${Array.from({ length: 8 }, () => pick('0123456789'.split(''))).join('')}`
  if (kind === 'date') {
    const days = 18 * 365 + Math.floor(Math.random() * (32 * 365))
    const d = new Date(Date.now() - days * 86400000)
    return d.toISOString().slice(0, 10)
  }
  if (kind === 'number') {
    const raw = option || '0-1000'
    const [a, b] = raw.split('-').map((x) => Number(x.trim()))
    const lo = Number.isFinite(a) ? a! : 0
    const hi = Number.isFinite(b) ? b! : 1000
    return String(Math.floor(Math.random() * (Math.max(lo, hi) - Math.min(lo, hi) + 1)) + Math.min(lo, hi))
  }
  if (kind === 'pick') {
    const choices = option.split(/[\n,]/).map((c) => c.trim()).filter(Boolean)
    return choices.length ? pick(choices) : ''
  }
  if (kind === 'name') {
    if (style === 'meaningful') {
      const last = pick(LAST)
      const first = pick(FIRST)
      return join === 'spaced' ? `${last} ${first}` : slug(last) + slug(first)
    }
    return fromPools(pools(charset), len(spec.length ?? 10, 10))
  }
  if (kind === 'username') {
    if (style === 'meaningful') return joinParts([pick(WORDS), String(Math.floor(Math.random() * 9999) + 1)], join, '')
    const n = len(spec.length ?? (Number(option) || 10), 10)
    return pick('abcdefghijklmnopqrstuvwxyz'.split('')) + fromPools(pools(charset ?? DEFAULT_CHARSET), Math.max(1, n - 1)).slice(0, n - 1)
  }
  if (kind === 'email') {
    const domain = option.replace(/^@/, '').trim() || 'example.com'
    return `${previewRandom({ ...spec, kind: 'username', join: 'adjacent' })}@${domain}`
  }
  if (kind === 'url') {
    if (style === 'meaningful') {
      const path = pick(WORDS) + (join === 'adjacent' ? '' : '-') + Math.random().toString(16).slice(2, 6)
      return `https://${pick(WORDS)}.${pick(TLDS)}/${path}`
    }
    return `https://${fromPools(pools({ ...DEFAULT_CHARSET, special: false, icons: false }), 8)}.example/${fromPools(pools(DEFAULT_CHARSET), 6)}`
  }
  if (kind === 'text') {
    if (style === 'meaningful') {
      const count = len(spec.length ?? 2, 2)
      return joinParts(Array.from({ length: count }, () => pick(WORDS)), join)
    }
    return fromPools(pools(charset ?? DEFAULT_CHARSET), len(spec.length ?? (Number(option) || 8), 8))
  }
  return ''
}

export function resolveForSubmit(src: ValueSource): string {
  if (typeof src === 'string') return src
  if (src.mode === 'custom') return src.value
  return previewRandom(src)
}
