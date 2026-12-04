import fs from 'node:fs'
import { launch, newPage, open, PHONE, signIn, WEB } from './browser.mjs'

const OUT = process.env.SHOTS ?? 'screenshots'
const PAGES = {
  teacher: ['overview', 'timetable', 'mine', 'todo', 'history'],
  dept_head: ['overview', 'timetable', 'leave', 'mine', 'todo', 'history', 'report'],
  bgh: ['overview', 'timetable', 'leave', 'mine', 'history', 'report', 'audit'],
  principal: ['overview', 'timetable', 'leave', 'history', 'report', 'audit'],
  admin: ['data', 'timetable', 'accounts', 'report', 'audit'],
}
const MIN_TAP = 43.5

const inspect = (phone) => {
  const name = (e) => `"${(e.textContent || e.getAttribute('aria-label') || e.tagName).trim().slice(0, 40)}"`
  const seen = [...document.querySelectorAll('button, a[href], input, select, textarea, summary')].filter((e) => e.getBoundingClientRect().height > 0 && !e.closest('[role=gridcell]') && !e.classList.contains('sr-only'))
  const out = []
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push(`trang tràn ngang ${document.documentElement.scrollWidth}px trên ${innerWidth}px`)
  for (const e of seen) {
    if (!e.labels?.length && !e.getAttribute('aria-label') && !e.textContent.trim() && !e.title) out.push(`không có tên: ${e.outerHTML.slice(0, 80)}`)
    if (phone && e.type !== 'checkbox' && e.type !== 'radio' && e.getBoundingClientRect().height < phone) out.push(`vùng chạm ${Math.round(e.getBoundingClientRect().height)}px: ${name(e)}`)
  }
  return out
}

fs.mkdirSync(OUT, { recursive: true })
const browser = await launch()
const problems = []
for (const [device, options] of [['web', WEB], ['phone', PHONE]]) {
  for (const [account, pages] of Object.entries(PAGES)) {
    const who = `${account}/${device}`
    const page = await newPage(browser, problems, who, options)
    await signIn(page, account)
    for (const view of pages) {
      await open(page, view)
      await page.waitForLoadState('networkidle')
      await page.waitForTimeout(400)
      for (const p of await page.evaluate(inspect, device === 'phone' ? MIN_TAP : 0)) problems.push(`${who}/${view}: ${p}`)
      await page.screenshot({ path: `${OUT}/${device}-${account}-${view}.png`, fullPage: device === 'phone' })
    }
    await page.context().close()
  }
}
await browser.close()
console.log(problems.length ? [...new Set(problems)].join('\n') : 'Không trang nào tràn ngang, thiếu tên nút, có vùng chạm nhỏ hay lỗi console.')
process.exitCode = problems.length ? 1 : 0
