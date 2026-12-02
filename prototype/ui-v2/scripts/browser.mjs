import fs from 'node:fs'
import { chromium } from 'playwright-core'

export const BASE = process.env.BASE ?? `http://localhost:${process.env.UI_PORT ?? 5273}/`
const PASSWORD = process.env.DEMO_PASSWORD ?? 'dev-only-password'
const CHROMES = ['/usr/bin/google-chrome-stable', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome']

export const WEB = { viewport: { width: 1440, height: 900 } }
export const PHONE = { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }

export const launch = () => chromium.launch({ executablePath: process.env.CHROME ?? CHROMES.find((p) => fs.existsSync(p)), args: ['--no-sandbox'] })

export async function newPage(browser, problems, who, options = WEB) {
  const page = await (await browser.newContext({ reducedMotion: 'reduce', ...options })).newPage()
  page.on('console', (m) => m.type() === 'error' && problems.push(`${who}: console: ${m.text()}`))
  page.on('pageerror', (e) => problems.push(`${who}: lỗi trang: ${e.message}`))
  page.on('requestfailed', (r) => r.failure()?.errorText !== 'net::ERR_ABORTED' && problems.push(`${who}: ${r.method()} ${r.url()}: ${r.failure()?.errorText}`))
  page.on('response', (r) => r.status() >= 400 && problems.push(`${who}: ${r.status()} ${r.request().method()} ${r.url()}`))
  return page
}

export async function signIn(page, account) {
  await page.goto(BASE)
  await fillLogin(page, account)
}

export async function fillLogin(page, account) {
  await page.getByLabel('Email trường').fill(`${account}@demo.vn`)
  await page.getByLabel('Mật khẩu', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  await page.getByRole('navigation').first().waitFor()
}

export const open = (page, hash) => page.goto(`${BASE}#/${hash}`)
