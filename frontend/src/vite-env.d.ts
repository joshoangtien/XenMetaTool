/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Backend origin, e.g. https://api.example.com. Empty → same origin (`/api` via Vite proxy / reverse proxy). */
  readonly VITE_API_URL?: string
  /** DEV ONLY: token sent automatically by `pnpm web`. Never set it for a production build. */
  readonly VITE_API_TOKEN?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

declare const __APP_VERSION__: string
