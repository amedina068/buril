import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { loadEnv, type Plugin } from 'vite'
import { defineConfig } from 'vitest/config'
import { budget } from './budget.ts'
import { PRODUCT_NAME } from './src/brand.ts'

// The dev server sends the API calls to `pyscrap serve`. PYSCRAP_API changes its address.
// changeOrigin stays false, so the browser Origin header gets to the CSRF check with no change.
const target = loadEnv('development', '.', 'PYSCRAP_')['PYSCRAP_API'] || 'http://127.0.0.1:8080'
const api = { target, changeOrigin: false }

// The footer shows the version of the server. The Docker web stage copies pyproject.toml for it.
const pyproject = fileURLToPath(new URL('../pyproject.toml', import.meta.url))
const toml = existsSync(pyproject) ? readFileSync(pyproject, 'utf8') : ''
const version = /^version = "(.+)"$/m.exec(toml)?.[1] ?? ''

// The tab title before the app runs, and a preload of the UI font, so that the text does not jump.
const head: Plugin = {
  name: 'head',
  transformIndexHtml: {
    order: 'post',
    handler: (_html, { bundle }) => [
      { tag: 'title', children: PRODUCT_NAME, injectTo: 'head' },
      ...Object.keys(bundle ?? {}).filter((name) => /instrument-sans-.*\.woff2$/.test(name)).map((name) => ({
        tag: 'link',
        attrs: { rel: 'preload', href: `/${name}`, as: 'font', type: 'font/woff2', crossorigin: true },
        injectTo: 'head' as const,
      })),
    ],
  },
}

export default defineConfig({
  plugins: [react(), tailwindcss(), head, budget()],
  define: { __APP_VERSION__: JSON.stringify(version) },
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  build: {
    outDir: '../src/pyscrap/static',
    emptyOutDir: true,
    // The server sends the CSP default-src 'self'. Thus the build must not have
    // inline scripts or data: URLs.
    modulePreload: { polyfill: false },
    assetsInlineLimit: 0,
  },
  server: { proxy: { '/admin/api': api, '/api': api, '/health': api } },
  // globals lets Testing Library unmount the components after each test.
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['src/setupTests.ts'],
    // The shadcn components are copied code. Lint and tsc check them, but the coverage floor does not.
    coverage: { exclude: ['src/components/ui/**'] },
    // jsdom with coverage is slow on a busy machine. 5 s timed out at a load of 40 on 12 cores.
    testTimeout: 20_000,
  },
})
