// Sinh ảnh giới thiệu cho màn đăng nhập từ chính bản thử (dữ liệu đã ẩn danh). Chạy lại khi giao diện đổi:
//   npm run dev  (một terminal)  ·  node scripts/login-assets.mjs
import { chromium } from 'playwright-core'
const B = 'http://127.0.0.1:5273/?instant=1&dev=0&now=09:12&'
const SHOTS = [
  ['teacher', 'role=teacher&flow=leave&step=draft'],
  ['head', 'role=head&view=leave&flow=leave&step=submitted&now=09:12'],
  ['vice', 'role=vice&flow=leave&step=submitted'],
  ['admin', 'role=admin&flow=import&step=applied&change=proposed'],
]
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome-stable', args: ['--no-sandbox'] })
const p = await b.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
for (const [n, q] of SHOTS) {
  await p.goto(B + q, { waitUntil: 'networkidle' }); await p.waitForTimeout(400)
  await p.screenshot({ path: `public/login/${n}.jpg`, type: 'jpeg', quality: 78 })
}
await b.close()
