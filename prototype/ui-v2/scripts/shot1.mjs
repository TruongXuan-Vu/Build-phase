import { chromium } from 'playwright-core'
const [,, url, out, w = '1440', h = '900', full = '1'] = process.argv
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome-stable', args: ['--no-sandbox'] })
const p = await b.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: 1 })
p.on('pageerror', (e) => console.log('PAGEERROR', e.message))
p.on('console', (m) => m.type() === 'error' && console.log('CONSOLE', m.text()))
await p.goto(url, { waitUntil: 'networkidle' })
await p.waitForTimeout(400)
if (full === '1') { const hh = await p.evaluate(() => Math.max(document.documentElement.scrollHeight, +innerHeight)); await p.setViewportSize({ width: +w, height: Math.min(hh, 2600) }); await p.waitForTimeout(250) }
await p.screenshot({ path: out })
await b.close()
