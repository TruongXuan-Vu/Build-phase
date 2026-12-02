// Kiểm tra truy cập nhanh: tương phản (tính, không ước lượng), phím tắt, tiêu điểm, giảm chuyển động/trong suốt.
import { chromium } from 'playwright-core'
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'
import { SUBJECTS } from '../src/data/subjects.ts'

const OUT = fileURLToPath(new URL('../screenshots/a11y-report.md', import.meta.url))
const BASE = process.env.BASE ?? 'http://127.0.0.1:5273/'
const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16))
const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }
const L = (c) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])
const cr = (a, b) => { const x = L(a), y = L(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05) }
const over = (fg, a, bg) => fg.map((v, i) => Math.round(v * a + bg[i] * (1 - a)))
let md = '# Kết quả kiểm tra truy cập (tự động + thủ công)\n\n'

// 1. Chữ trên nền và kính, xét TỪNG điểm dừng của nền (trường hợp xấu nhất). Giá trị lấy từ src/tokens.css.
// Bố cục tràn màn hình: nền #f4f6f8 + 4 mảng pastel. Tâm mỗi mảng là điểm đậm nhất của mảng đó.
const blend = (c, a, bg) => over(hex(c), a, bg)
const stops = { 'nền #f4f6f8': '#f4f6f8', 'xanh ngọc #bfe3d6': '#bfe3d6', 'xanh dương #c7dcf5': '#c7dcf5', 'hồng #f3d3dc': '#f3d3dc', 'be #efe3cf': '#efe3cf' }
const W = '#ffffff', white = [255, 255, 255]
const raw = (st) => hex(st)
const chat = (st) => blend(W, 0.45, raw(st)) // kính sáng 45%
const float = () => blend(W, 0.96, hex('#1a1f1c')) // thanh duyệt 96% trắng, xét khi đè lên chữ tối (xấu nhất)
let fails = 0
md += '## 1. Chữ trên nền, thanh điều hướng và kính (chồng lớp đúng thứ tự trên từng điểm dừng của nền; chưa tính độ nhòe của blur, nên là cận xấu)\n\n| Lớp | Chữ | Tệ nhất | Điểm dừng tệ nhất | Đạt AA 4,5? |\n|---|---|---|---|---|\n'
// info = true: cặp màu KHÔNG được dùng trong giao diện, chỉ in ra để ghi nhận vì sao tránh; không tính vào tổng
const rowFg = (gn, tn, fgOf, bgOf, info = false, need = 4.5) => { let worst = 99, wn = ''; for (const [sn, st] of Object.entries(stops)) { const r = cr(fgOf(st), bgOf(st)); if (r < worst) { worst = r; wn = sn } } if (worst < need && !info) fails++; md += `| ${gn} | ${tn} | ${worst.toFixed(2)}:1 | ${wn} | ${worst >= need ? 'có' : 'KHÔNG'} |\n` }
const wa = (a, under) => (st) => blend(W, a, under(st))
const ink = () => hex('#1a1f1c'), ink2 = () => hex('#3a413d'), ink3 = () => hex('#6b726e')
rowFg('nền trang (tiêu đề trang 44px)', 'chữ chính #1a1f1c', ink, raw)
rowFg('nền trang (dòng phụ dưới tiêu đề)', 'chữ phụ #3a413d', ink2, raw)
const nav = () => hex('#1f2421')
rowFg('thanh điều hướng #1f2421', 'trắng (tên sản phẩm)', () => white, nav)
rowFg('thanh điều hướng #1f2421', 'trắng 80% (mục chưa chọn)', wa(0.8, nav), nav)
rowFg('thanh điều hướng #1f2421', 'trắng 75% (tên trường)', wa(0.75, nav), nav)
rowFg('mục đang chọn (trắng 14% trên #1f2421)', 'trắng', () => white, (st) => blend(W, 0.14, nav(st)))
rowFg('mục chưa chọn khi rê chuột (trắng 8%)', 'trắng 80%', (st) => blend(W, 0.8, blend(W, 0.08, nav(st))), (st) => blend(W, 0.08, nav(st)))
rowFg('khung chat kính sáng 45%', 'chữ chính #1a1f1c (tiêu đề)', ink, chat)
rowFg('khung chat kính sáng 45%', 'chữ phụ #3a413d (trạng thái)', ink2, chat)
rowFg('khung chat kính sáng 45%', 'chữ mờ #6b726e (KHÔNG dùng: chỉ để ghi nhận)', ink3, chat, true)
rowFg('chữ mờ #6b726e trên thẻ trắng', 'chữ mờ', ink3, () => white)
rowFg('chữ mờ #6b726e trên ô xám #f0f0f0 (KHÔNG dùng: chỉ để ghi nhận)', 'chữ mờ', ink3, () => hex('#f0f0f0'), true)
rowFg('chữ phụ #3a413d trên ô xám #f0f0f0', 'chữ phụ', ink2, () => hex('#f0f0f0'))
rowFg('thanh duyệt 96% trắng (đè lên chữ tối của thẻ: xấu nhất)', 'chữ phụ #3a413d', ink2, float)
md += '\nChữ mờ #6b726e chỉ đặt trên trắng đặc. Trên kính 45% hay ô xám #f0f0f0 nó không đạt, nên ở đó dùng chữ phụ #3a413d.\n'
md += '\n## 2. Nút\n\n| Nút | Chữ | Tệ nhất | Điểm dừng tệ nhất | Đạt AA 4,5? |\n|---|---|---|---|---|\n'
const glassBtn = (under) => (st) => over([70, 76, 82], 0.8, under(st))
rowFg('nút kính rgba(70,76,82,.8) trên thẻ trắng', 'trắng', () => white, glassBtn(() => white))
rowFg('nút kính trên thanh duyệt', 'trắng', () => white, glassBtn(() => white))
rowFg('nút kính (nút Gửi) trên kính chat 45%', 'trắng', () => white, glassBtn(chat))
rowFg('nút chính #1c211e', 'trắng', () => white, () => hex('#1c211e'))
md += '\n## 3. Huy hiệu và trạng thái (chữ trên nền huy hiệu, đặt trên thẻ trắng)\n\n| Huy hiệu | Nền | Chữ | Tỉ lệ | Đạt AA? |\n|---|---|---|---|---|\n'
for (const [n, bg, fg] of [['Thông tin', '#eef0ff', '#3e45c2'], ['Cảnh báo / Cần người', '#fde3cf', '#8a3f0d'], ['Trung tính', '#f0f0f0', '#555555'], ['Đã chốt', '#dff3e6', '#1f6b3a'], ['Lỗi / Trùng tiết', '#fde4e4', '#9b1c1c'], ['Đề xuất', '#efeaff', '#4b2fa8']]) { const r = cr(hex(fg), hex(bg)); if (r < 4.5) fails++; md += `| ${n} | ${bg} | ${fg} | ${r.toFixed(2)}:1 | ${r >= 4.5 ? 'có' : 'KHÔNG'} |\n` }
md += `\nChữ trên ô thời khóa biểu (#1a1f1c trên trắng, viền ô #e6e9e7): ${cr(hex('#1a1f1c'), white).toFixed(2)}:1 · trên ô không phải tiết học #f0f0f0: ${cr(hex('#1a1f1c'), hex('#f0f0f0')).toFixed(2)}:1 · chữ "Trống" #6b726e trên trắng: ${cr(hex('#6b726e'), white).toFixed(2)}:1 (màu #9AA09C được yêu cầu chỉ đạt ${cr(hex('#9aa09c'), white).toFixed(2)}:1, nên dùng màu chữ mờ)\n`
md += `\nMàu môn học giờ chỉ là chấm 10px cạnh tên môn (tên môn luôn in chữ), nên không mang thông tin một mình; ${Object.keys(SUBJECTS).length} màu không cần đạt 4,5:1.\n`
md += `\nViền ô nhập #8b928e trên trắng (phi văn bản, cần ≥ 3:1): ${cr(hex('#8b928e'), white).toFixed(2)}:1 · Thanh tiến độ #a3b54a trên #dde2e6 (trang trí, có số % bằng chữ): ${cr(hex('#a3b54a'), hex('#dde2e6')).toFixed(2)}:1\n`
md += `\n**Tổng số cặp chữ không đạt 4,5:1: ${fails}.**\n\n`

// 2. Trình duyệt
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome-stable', args: ['--no-sandbox'] })
const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } })
const p = await ctx.newPage()
await p.goto(`${BASE}?instant=1&dev=0&role=vice&flow=leave&step=submitted&plans=flat`, { waitUntil: 'networkidle' })
md += '\n## 3. Bàn phím và tiêu điểm (trang duyệt gói, Phó hiệu trưởng)\n\n'
let tabs = 0, reached = false
for (let i = 0; i < 40; i++) { await p.keyboard.press('Tab'); tabs++; if (await p.evaluate(() => document.activeElement?.getAttribute('role') === 'gridcell')) { reached = true; break } }
md += `- Số lần Tab để vào lưới thời khóa biểu: ${reached ? tabs : 'không tới được trong 40 lần'} (lưới 8×5 chỉ là MỘT điểm dừng, roving tabindex).\n`
const before = await p.evaluate(() => document.activeElement?.getAttribute('data-rc'))
await p.keyboard.press('ArrowDown'); await p.waitForTimeout(80); await p.keyboard.press('ArrowRight'); await p.waitForTimeout(80)
const after = await p.evaluate(() => document.activeElement?.getAttribute('data-rc'))
md += `- Phím mũi tên đổi ô: ${before} → ${after} (${before !== after ? 'đạt' : 'KHÔNG đạt'}).\n`
for (const k of ['ArrowLeft', 'ArrowLeft']) { await p.keyboard.press(k); await p.waitForTimeout(80) } // về cột Thứ Ba: ô thuộc đơn nghỉ
await p.waitForTimeout(100) // focusCell dời tiêu điểm trong requestAnimationFrame
await p.keyboard.press('Enter')
const dlgOpen = await p.getByRole('dialog').waitFor({ state: 'visible', timeout: 2000 }).then(() => 1, () => 0)
const sel = await p.evaluate(() => document.querySelector('[role=gridcell][aria-selected=true]')?.getAttribute('data-slot'))
md += `- Enter chọn ô và mở popup phương án của tiết đó: ô được chọn ${sel ?? 'không có'}, popup ${dlgOpen ? 'mở' : 'KHÔNG mở'}.\n`
await p.keyboard.press('Escape')
const escOk = await p.getByRole('dialog').waitFor({ state: 'detached', timeout: 2000 }).then(() => p.waitForFunction(() => document.activeElement?.getAttribute('role') === 'gridcell', null, { timeout: 2000 })).then(() => true, () => false)
md += `- Esc đóng popup phương án và trả tiêu điểm về lưới: ${escOk ? 'có' : 'KHÔNG'}.\n`
const ring = await p.evaluate(() => getComputedStyle(document.activeElement).boxShadow)
md += `- Vòng tiêu điểm hai lớp (tối + trắng) khi focus bàn phím: ${ring.includes('rgb(26, 31, 28)') && ring.includes('rgb(255, 255, 255)') ? 'có' : 'KHÔNG thấy: ' + ring}\n`
// Tab qua các nút còn lại, kiểm tra mọi phần tử focus được có vòng
let noRing = 0, total = 0
await p.evaluate(() => document.body.focus())
for (let i = 0; i < 60; i++) { await p.keyboard.press('Tab'); const r = await p.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null; const cs = getComputedStyle(e); return cs.boxShadow !== 'none' || cs.outlineStyle !== 'none' }); if (r === null) continue; total++; if (!r) noRing++ }
md += `- Trong 60 lần Tab tiếp theo, ${total - noRing}/${total} điểm dừng có vòng tiêu điểm nhìn thấy.\n`
// Nút duyệt qua bàn phím
await p.goto(`${BASE}?instant=1&dev=0&role=vice&flow=leave&step=submitted&plans=flat`, { waitUntil: 'networkidle' })
await p.getByRole('button', { name: /^Duyệt (cả gói|\d+ tiết)/ }).focus(); await p.keyboard.press('Enter')
md += `- Duyệt gói bằng Enter: ${await p.getByText('Đã duyệt lúc 08:35').first().isVisible() ? 'chạy được' : 'KHÔNG chạy'}.\n`
// Dialog: focus trap + Esc
await p.goto(`${BASE}?instant=1&dev=0&role=vice&view=report`, { waitUntil: 'networkidle' })
await p.getByRole('button', { name: 'Xuất báo cáo' }).click()
const blurOff = await p.evaluate(() => { const g = document.querySelector('.glass-light'); return getComputedStyle(g).backdropFilter })
md += `- Hộp thoại mở: backdrop-filter của khung Trợ lý = "${blurOff}" (mong đợi none: tối đa 2–3 lớp mờ).\n`
for (let i = 0; i < 8; i++) await p.keyboard.press('Tab')
const inDlg = await p.evaluate(() => !!document.activeElement?.closest('[role=dialog]'))
md += `- Sau 8 lần Tab, tiêu điểm vẫn trong hộp thoại: ${inDlg ? 'có (focus trap)' : 'KHÔNG'}.\n`
await p.keyboard.press('Escape')
md += `- Esc đóng hộp thoại: ${await p.getByRole('dialog').count() === 0 ? 'có' : 'KHÔNG'}.\n`
// Số lớp mờ
await p.goto(`${BASE}?instant=1&dev=0&role=vice&flow=leave&step=submitted&plans=flat`, { waitUntil: 'networkidle' })
const layers = await p.evaluate(() => [...document.querySelectorAll('*')].filter((e) => { const v = getComputedStyle(e).backdropFilter; return v && v !== 'none' }).length)
md += `- Số phần tử có blur trên màn duyệt gói (web): ${layers} (chỉ khung Trợ lý điều phối).\n`
const gridBlur = await p.evaluate(() => [...document.querySelectorAll('[role=grid], [role=grid] *')].filter((e) => { const v = getComputedStyle(e).backdropFilter; return v && v !== 'none' }).length)
md += `- Phần tử blur BÊN TRONG lưới: ${gridBlur}.\n`
await ctx.close()
// Giảm chuyển động
const c2 = await b.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' })
const p2 = await c2.newPage()
await p2.goto(`${BASE}?instant=1&dev=0&role=vice&flow=leave&step=submitted&plans=cover`, { waitUntil: 'networkidle' })
const tf = await p2.evaluate(() => [...document.querySelectorAll('.cf-card')].map((e) => getComputedStyle(e).transform))
md += `\n## 4. Giảm chuyển động / trong suốt\n\n- prefers-reduced-motion: cover flow còn xoay 3D? ${tf.every((t) => t === 'none') ? 'không (thẻ phẳng, xem ảnh web-07-fallback-reduced-motion-coverflow)' : 'CÓ: ' + tf.join(' | ')}\n`
await c2.close()
const c3 = await b.newContext({ viewport: { width: 1440, height: 900 } })
const p3 = await c3.newPage()
const cdp = await c3.newCDPSession(p3)
await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-transparency', value: 'reduce' }] })
await p3.goto(`${BASE}?instant=1&dev=0&role=vice&flow=leave&step=submitted&plans=flat`, { waitUntil: 'networkidle' })
const bf = await p3.evaluate(() => [...document.querySelectorAll('*')].filter((e) => { const v = getComputedStyle(e).backdropFilter; return v && v !== 'none' }).length)
md += `- prefers-reduced-transparency (CDP): số phần tử còn blur = ${bf} (mong đợi 0); kính chuyển sang màu đặc.\n`
await c3.close()
// Chạm điện thoại
const c4 = await b.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
const p4 = await c4.newPage()
let small = 0
for (const q of ['role=teacher&view=overview', 'role=vice&flow=leave&step=submitted', 'role=teacher&view=approve&cover=pending']) {
  await p4.goto(`${BASE}?instant=1&dev=0&${q}`, { waitUntil: 'networkidle' })
  const sm = await p4.evaluate(() => [...document.querySelectorAll('button, select, summary, [role=radio], [role=tab]')].filter((e) => { const r = e.getBoundingClientRect(); return r.height > 0 && r.height < 43.5 && !e.closest('[role=gridcell]') && !e.classList.contains('sr-only') }).map((e) => (e.textContent || e.getAttribute('aria-label') || '').trim().slice(0, 20) + ' ' + Math.round(e.getBoundingClientRect().height)))
  small += sm.length; if (sm.length) console.log(q, sm)
}
md += `\n## 5. Vùng chạm điện thoại\n\n- Số điều khiển cao dưới 44px trên 3 màn mẫu (không tính ô lưới): ${small}.\n`
await c4.close(); await b.close()
fs.writeFileSync(OUT, md)
console.log(md)
console.log('cặp chữ không đạt:', fails)
