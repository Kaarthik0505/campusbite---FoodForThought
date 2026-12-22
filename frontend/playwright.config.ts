import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  outputDir: './test-results',
  fullyParallel: true,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:3035',
    viewport: { width: 430, height: 900 },
  },
  webServer: {
    command: 'npm run dev -- --hostname 127.0.0.1 --port 3035',
    url: 'http://127.0.0.1:3035',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: {
      NEXT_PUBLIC_API_URL: 'http://localhost:8000/api/v1',
    },
  },
})
