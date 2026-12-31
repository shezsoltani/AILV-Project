import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  forbidOnly: Boolean(process.env.CI),
  reporter: [
    ['list'],
    ['html', { open: 'never' }],
    ['junit', { outputFile: 'reports/junit.xml' }],
  ],
  // Eine Generierung fragt ihren Stand nur alle zwei Sekunden ab.
  expect: { timeout: 15_000 },
  use: {
    ...devices['Desktop Chrome'],
    baseURL: 'http://localhost:8090',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
});
