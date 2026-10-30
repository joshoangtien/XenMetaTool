export const platforms = [
  { key: 'chatgpt', label: 'ChatGPT', dot: 'bg-emerald-500', url: 'https://chatgpt.com', billingUrl: 'https://chatgpt.com/#pricing' },
  { key: 'cursor', label: 'Cursor', dot: 'bg-zinc-500', url: 'https://cursor.com/dashboard', billingUrl: 'https://cursor.com/pricing' },
  { key: 'grok', label: 'Grok', dot: 'bg-slate-400', url: 'https://grok.com', billingUrl: 'https://grok.com/plans' },
  { key: 'kiro', label: 'Kiro', dot: 'bg-violet-500', url: 'https://app.kiro.dev', billingUrl: 'https://kiro.dev/pricing' },
  { key: 'gemini', label: 'Gemini', dot: 'bg-sky-500', url: 'https://gemini.google.com', billingUrl: 'https://one.google.com/about/plans' },
  { key: 'deepseek', label: 'DeepSeek', dot: 'bg-blue-600', url: 'https://chat.deepseek.com', billingUrl: 'https://platform.deepseek.com/top_up' },
] as const

export type PlatformKey = (typeof platforms)[number]['key']

export const platformOf = (key: string) => platforms.find((p) => p.key === key) ?? platforms[0]

