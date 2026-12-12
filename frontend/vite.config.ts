/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The API runs on :8000 (python -m app.serve). The dev server and `vite preview` forward
// /api to it WITHOUT changing the Host header, so the backend sees the browser's own
// origin (http://localhost:5173) and its CSRF/Origin checks treat the SPA as same-origin.
// See docs/frontend-api-guide.md, section 5.
const backend = process.env.LUMEN_API ?? 'http://127.0.0.1:8000'
const proxy = { '/api': { target: backend, changeOrigin: false } }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, strictPort: true, proxy },
  preview: { port: 4173, strictPort: true, proxy },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
  },
})
