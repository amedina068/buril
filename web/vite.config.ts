import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'
import { budget } from './budget.ts'

// The dev server sends the API calls to `pyscrap serve`. PYSCRAP_API changes its address.
// changeOrigin stays false, so the browser Origin header gets to the CSRF check with no change.
const target = loadEnv('development', '.', 'PYSCRAP_')['PYSCRAP_API'] || 'http://127.0.0.1:8080'
const api = { target, changeOrigin: false }

export default defineConfig({
  plugins: [react(), tailwindcss(), budget()],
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
