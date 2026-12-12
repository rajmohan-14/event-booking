import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests against the REAL backend: no mocks. Before running:
 *   backend:  COOKIE_SECURE=false python -m app.serve   (port 8000, after `python -m app.cli seed-demo`)
 *   frontend: npm run test:e2e   (builds, then serves the build with `vite preview` on 4173,
 *             which proxies /api to the backend like the dev server does)
 * BROWSER_EXECUTABLE may point at an installed Chrome instead of Playwright's Chromium.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  expect: { timeout: 7_000 },
  fullyParallel: false,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: 'http://localhost:4173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    launchOptions: {
      executablePath: process.env.BROWSER_EXECUTABLE || undefined,
      args: ['--no-proxy-server'],
    },
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'mobile', use: { ...devices['Pixel 7'] }, testMatch: /mobile\.spec\.ts/ },
  ],
  webServer: {
    command: 'npm run build && npx vite preview --port 4173 --strictPort',
    url: 'http://localhost:4173',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
})
