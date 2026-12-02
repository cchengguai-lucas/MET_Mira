import { defineConfig } from '@playwright/test'
import { join } from 'node:path'
import { tmpdir } from 'node:os'

const runId = process.env.METJIRA_E2E_RUN_ID ?? `${process.pid}-${Date.now()}`
const port = Number(process.env.METJIRA_E2E_PORT ?? 8810)
const baseURL = `http://127.0.0.1:${port}`
const mockPort = Number(process.env.METJIRA_E2E_MOCK_PORT ?? 18821)
const mockToken = process.env.METJIRA_E2E_MOCK_TOKEN ?? 'mira-e2e-synthetic-token'
const python =
  process.env.METJIRA_PYTHON?.trim() || (process.platform === 'win32' ? 'python' : 'python3')
const dataDir = join(tmpdir(), `metjira-e2e-${runId}`)

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  workers: 1,
  use: { baseURL, trace: 'retain-on-failure' },
  webServer: [
    {
      command: `cd .. && "${python}" -m uvicorn backend.main:app --port ${port}`,
      url: `${baseURL}/api/health`,
      timeout: 60_000,
      reuseExistingServer: false,
      env: {
        METJIRA_DATABASE_URL: process.env.METJIRA_E2E_DATABASE_URL ?? `sqlite:///${join(dataDir, 'metjira.db')}`,
        METJIRA_DATA_DIR: dataDir,
        METJIRA_AUTH_MODE: 'local',
        METJIRA_ADMIN_PASSWORD: 'admin-pass',
        METJIRA_SCHEDULER: 'false',
        METJIRA_LLM_ENABLED: 'false',
        METJIRA_DEPLOY_ENV: 'staging',
        METJIRA_SEED_SAMPLE_PROJECT: 'true',
        METJIRA_SOFTWARE_JIRA_URL: `http://127.0.0.1:${mockPort}`,
        METJIRA_SOFTWARE_JIRA_TOKEN: mockToken,
        // httpx parses NO_PROXY entries as URL patterns; keep loopback literal.
        NO_PROXY: '127.0.0.1,localhost',
        no_proxy: '127.0.0.1,localhost',
      },
    },
    {
      command: `cd .. && "${python}" scripts/demo/mock_software_jira.py --port ${mockPort}`,
      url: `http://127.0.0.1:${mockPort}/`,
      timeout: 60_000,
      reuseExistingServer: false,
      env: { MIRA_MOCK_JIRA_TOKEN: mockToken },
    },
  ],
})
