/** The only place that reads `import.meta.env` — everything else imports from here. */
export const env = {
  mode: import.meta.env.MODE,
  isDev: import.meta.env.DEV,
  apiUrl: (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, ''),
  // A token baked into a bundle is public; only ever honour it on the local dev server.
  devToken: import.meta.env.DEV ? (import.meta.env.VITE_API_TOKEN ?? '') : '',
  appVersion: typeof __APP_VERSION__ === 'string' ? __APP_VERSION__ : '0.0.0',
} as const
