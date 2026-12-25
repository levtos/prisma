import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './browser',
  fullyParallel: false,
  use: { baseURL: 'http://127.0.0.1:4174' },
  projects: [{ name: 'firefox', use: { ...devices['Desktop Firefox'] } }],
  // The second server is the real API with an in-memory store, for browser/start.spec.ts.
  webServer: [
    { command: 'node browser/serve.mjs', url: 'http://127.0.0.1:4174', reuseExistingServer: false },
    { command: 'uv run --project .. python ../dev/workbench_demo.py --seed --port 4175', url: 'http://127.0.0.1:4175', reuseExistingServer: false, timeout: 180_000 },
    // A hundred contracts and a week of history on PostgreSQL, for browser/walk.spec.ts.
    ...(process.env.TEST_DATABASE_DSN ? [{ command: 'uv run --project .. python ../dev/workbench_demo.py --household --port 4176', url: 'http://127.0.0.1:4176', reuseExistingServer: false, timeout: 180_000 }] : []),
  ],
});
