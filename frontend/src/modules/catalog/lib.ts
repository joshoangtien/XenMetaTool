const KEY_RE = /^[a-z0-9_-]{1,40}$/

export const isValidKey = (key: string) => KEY_RE.test(key)

/** A key from what the admin typed as a name: `Team Plus` → `team-plus`. They can still edit it. */
export const keyFromLabel = (label: string) =>
  label
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .replace(/đ/gi, 'd')
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 40)

export const isWebUrl = (url: string) => !url || /^https?:\/\//.test(url)

/** Next free position, so a new row lands at the end. */
export const nextPosition = (rows: unknown[]) => rows.length
