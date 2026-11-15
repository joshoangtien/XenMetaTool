/// <reference types="vitest/config" />
import { readFileSync } from 'node:fs'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const pkg = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')) as { version: string }

export default defineConfig(({ mode }) => {
  // .env, .env.local, .env.[mode], .env.[mode].local — only VITE_* reach the bundle
  const env = loadEnv(mode, import.meta.dirname, '')
  const backend = env.XENMETA_API_URL || 'http://127.0.0.1:18600'

  if (mode === 'production' && env.VITE_API_TOKEN) {
    throw new Error('VITE_API_TOKEN must not be set for production builds — it would be published in the bundle')
  }

  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { '@': `${import.meta.dirname}/src` } },
    define: { __APP_VERSION__: JSON.stringify(pkg.version) },
    clearScreen: false,
    build: {
      target: 'es2023',
      sourcemap: mode !== 'production',
      rollupOptions: {
        output: {
          // stable vendor chunks: app updates don't invalidate the cached framework code
          manualChunks: (id) => {
            if (!id.includes('node_modules')) return
            // @tiptap/react không phải React: để nó (và ProseMirror) nằm trong chunk lười của màn Blog
            if (id.includes('@tiptap')) return
            if (/[\\/](react|react-dom|react-router|scheduler)[\\/]/.test(id)) return 'react'
            if (/[\\/](radix-ui|@radix-ui|cmdk)[\\/]/.test(id)) return 'ui'
            if (/[\\/](motion|framer-motion|motion-dom|motion-utils)[\\/]/.test(id)) return 'motion'
            if (/[\\/](i18next|react-i18next|@tanstack)[\\/]/.test(id)) return 'data'
          },
        },
      },
    },
    server: {
      port: 5173,
      strictPort: true,
      host: '127.0.0.1',
      proxy: {
        '/api': { target: backend, changeOrigin: false },
        // blog public của module shop do backend dựng
        '/blog': { target: backend, changeOrigin: false },
        '/media': { target: backend, changeOrigin: false },
      },
    },
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      css: false,
      restoreMocks: true,
    },
  }
})
