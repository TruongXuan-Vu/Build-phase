// Kiểm tra truy cập nhanh: tương phản (tính, không ước lượng), phím tắt, tiêu điểm, giảm chuyển động/trong suốt.
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'
import { launch, newPage, open, signIn, WEB } from './browser.mjs'

const OUT = fileURLToPath(new URL('../screenshots/a11y-report.md', import.meta.url))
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
md += `\nMàu môn học giờ chỉ là chấm 10px cạnh tên môn (tên môn luôn in chữ), nên không mang thông tin một mình; các màu này không cần đạt 4,5:1.\n`
md += `\nViền ô nhập #8b928e trên trắng (phi văn bản, cần ≥ 3:1): ${cr(hex('#8b928e'), white).toFixed(2)}:1 · Thanh tiến độ #a3b54a trên #dde2e6 (trang trí, có số % bằng chữ): ${cr(hex('#a3b54a'), hex('#dde2e6')).toFixed(2)}:1\n`
md += `\n**Tổng số cặp chữ không đạt 4,5:1: ${fails}.**\n\n`

const b = await launch()
const problems = []
const check = (text, ok) => { md += `- ${text}: ${ok ? 'đạt' : 'KHÔNG ĐẠT'}.\n`; if (!ok) fails++ }
const blurred = (p, root = '*') => p.evaluate((q) => [...document.querySelectorAll(q)].filter((e) => !['', 'none'].includes(getComputedStyle(e).backdropFilter)).length, root)
const p = await newPage(b, problems, 'a11y', { ...WEB, reducedMotion: 'no-preference' })
await signIn(p, 'bgh')
await open(p, 'timetable')
await p.locator('[role=gridcell]').first().waitFor()
md += '\n## 4. Bàn phím, tiêu điểm, lớp mờ\n\n'
const focused = (attr) => p.evaluate((a) => document.activeElement?.getAttribute(a), attr)
let tabs = 0
while (tabs++ < 50 && (await focused('role')) !== 'gridcell') await p.keyboard.press('Tab')
check('Tab tới được lưới thời khóa biểu', (await focused('role')) === 'gridcell')
check('Lưới chỉ là một điểm dừng Tab', (await p.locator('[role=gridcell][tabindex="0"]').count()) === 1)
const from = await focused('data-rc')
await p.keyboard.press('ArrowDown')
await p.waitForTimeout(100)
check('Phím mũi tên đổi ô', (await focused('data-rc')) !== from)
let bare = 0
for (let i = 0; i < 60; i++) {
  await p.keyboard.press('Tab')
  if (await p.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return false; const c = getComputedStyle(e.closest('.composer textarea') ? e.closest('.composer') : e); return c.boxShadow === 'none' && c.outlineStyle === 'none' })) bare++
}
check('Mọi điểm dừng trong 60 lần Tab có vòng tiêu điểm', bare === 0)
check('Không phần tử nào trong lưới có lớp mờ', (await blurred(p, '[role=grid], [role=grid] *')) === 0)
const memory = p.getByRole('button', { name: /^Trợ lý đang nhớ/ })
await memory.click()
await p.getByRole('dialog').waitFor()
for (let i = 0; i < 8; i++) await p.keyboard.press('Tab')
check('Hộp thoại giữ tiêu điểm bên trong', await p.evaluate(() => !!document.activeElement?.closest('[role=dialog]')))
await p.keyboard.press('Escape')
await p.getByRole('dialog').waitFor({ state: 'detached' })
check('Esc đóng hộp thoại và trả tiêu điểm về nút đã mở', await memory.evaluate((e) => e === document.activeElement))
const cdp = await p.context().newCDPSession(p)
await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-transparency', value: 'reduce' }] })
check('prefers-reduced-transparency tắt hết lớp mờ', (await blurred(p)) === 0)
await b.close()
check('Không có lỗi console', problems.length === 0)
fs.mkdirSync(fileURLToPath(new URL('../screenshots', import.meta.url)), { recursive: true })
fs.writeFileSync(OUT, md)
console.log(md, problems.join('\n'))
console.log('Số mục không đạt:', fails)
process.exitCode = fails ? 1 : 0
