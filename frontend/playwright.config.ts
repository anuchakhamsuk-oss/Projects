import { existsSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { defineConfig } from '@playwright/test'

// Runs against the real backend with an empty, temporary data folder. Build the dashboard first: npm run build
const win = process.platform === 'win32'
const venv = resolve(import.meta.dirname, '../backend/.venv', win ? 'Scripts/python.exe' : 'bin/python')
const port = 8799
process.env.ROS_E2E_DATA ??= join(tmpdir(), `revenue-os-e2e-${Date.now()}`)

export default defineConfig({
  testDir: 'e2e', workers: 1, timeout: 60_000, expect: { timeout: 10_000 }, reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: `http://127.0.0.1:${port}`, locale: 'en-GB', timezoneId: 'Asia/Bangkok', actionTimeout: 15_000, viewport: { width: 1360, height: 900 }, screenshot: 'only-on-failure' },
  webServer: {
    command: `"${existsSync(venv) ? venv : 'python'}" -m revenue_os serve`, cwd: resolve(import.meta.dirname, '../backend'), url: `http://127.0.0.1:${port}/api/health`,
    env: { REVENUE_OS_DATA_DIR: process.env.ROS_E2E_DATA, REVENUE_OS_PORT: String(port) }, timeout: 60_000, reuseExistingServer: false,
  },
})
