import { launch, newPage, open, signIn } from './browser.mjs'

const SHOTS = [['teacher', 'teacher', 'mine'], ['head', 'dept_head', 'leave'], ['vice', 'bgh', 'leave'], ['admin', 'admin', 'data']]
const browser = await launch()
for (const [name, account, view] of SHOTS) {
  const page = await newPage(browser, [], name, { viewport: { width: 1440, height: 900 } })
  await signIn(page, account)
  await open(page, view)
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(400)
  if (view === 'data') await page.getByLabel('Viết một câu').fill('Từ 14/12, Toán lớp 6A chuyển cho Trịnh Tố Oanh')
  await page.screenshot({ path: `public/login/${name}.jpg`, type: 'jpeg', quality: 78 })
}
await browser.close()
