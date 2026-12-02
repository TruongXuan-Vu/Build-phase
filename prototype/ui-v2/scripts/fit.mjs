import { launch, newPage, signIn } from './browser.mjs'

const SIZES = [[1280, 720], [1366, 768], [1440, 900], [1920, 1080]]
const WHOLE = ['Tổng quan', 'Thời khóa biểu', 'Đơn của tôi']
const problems = []
const browser = await launch()
for (const who of ['teacher', 'dept_head', 'principal', 'admin']) {
  const page = await newPage(browser, problems, who)
  await signIn(page, who)
  for (const tab of await page.getByRole('navigation', { name: 'Các trang' }).getByRole('button').all()) {
    const name = await tab.innerText()
    await tab.click()
    await page.waitForLoadState('networkidle')
    for (const [width, height] of SIZES) {
      await page.setViewportSize({ width, height })
      await page.waitForTimeout(150)
      const over = await page.evaluate(() => {
        const root = document.documentElement, content = document.querySelector('main > div')
        return { y: root.scrollHeight - innerHeight, x: root.scrollWidth - innerWidth, inner: content.scrollHeight - content.clientHeight }
      })
      const bad = over.x > 0 || over.y > 0 || (WHOLE.includes(name) && over.inner > 0)
      if (bad) problems.push(`${who}, ${name}, ${width}x${height}: tràn ${JSON.stringify(over)}`)
    }
  }
}
await browser.close()
console.log(problems.join('\n') || 'Đạt: không trang nào tràn cửa sổ.')
process.exitCode = problems.length ? 1 : 0
