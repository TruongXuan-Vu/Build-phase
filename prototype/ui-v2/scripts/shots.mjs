// Chụp màn hình mọi luồng ở 1440px và 390px bằng liên kết sâu (không bấm qua hoạt ảnh). Chạy: npm run shots (cần `npm run dev` đang chạy).
import { chromium } from 'playwright-core'
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'

const BASE = process.env.BASE ?? 'http://127.0.0.1:5273/'
const OUT = fileURLToPath(new URL('../screenshots/', import.meta.url))
fs.mkdirSync(OUT, { recursive: true })
const Q = 'instant=1&dev=0&now=09:12' // giờ cố định để vạch "bây giờ" ổn định giữa các lần chụp
const W = (name, qs, extra = {}) => ({ name: `web-${name}`, w: 1440, h: 900, qs, tall: true, ...extra })
const M = (name, qs, extra = {}) => ({ name: `mobile-${name}`, w: 390, h: 844, mobile: true, qs, ...extra })

const SHOTS = [
  // 1. Tổng quan buổi sáng
  W('01-overview-teacher', 'role=teacher&view=overview'),
  W('01-overview-head-by-class', 'role=head&view=overview'),
  W('01-overview-head-by-teacher', 'role=head&view=overview&mode=teacher'),
  W('01-overview-vice', 'role=vice&view=overview'),
  M('01-overview-teacher', 'role=teacher&view=overview', { tall: true }),
  M('01-overview-head', 'role=head&view=overview', { tall: true }),
  // 2. Xin nghỉ một câu
  W('02-leave-1-idle', 'role=teacher&flow=leave&step=idle'),
  W('02-leave-2-drafting', 'role=teacher&flow=leave&step=drafting&done=2'),
  W('02-leave-3-draft-teacher-coverflow', 'role=teacher&flow=leave&step=draft&plans=cover'),
  W('02-leave-3-draft-teacher-flat', 'role=teacher&flow=leave&step=draft&plans=flat'),
  W('02-leave-3b-teacher-detail-draft', 'role=teacher&flow=leave&step=draft&detail=current&pref=1'),
  W('02-leave-4-submitted-vice-coverflow', 'role=vice&flow=leave&step=submitted&plans=cover&open=1&pref=1&note=1&sel=' + encodeURIComponent('9B|2|4')),
  W('02-leave-4-submitted-vice-flat', 'role=vice&flow=leave&step=submitted&plans=flat'),
  W('02-leave-5-vice-edited-cell', 'role=vice&flow=leave&step=submitted&plans=flat&edited=1&open=1&sel=' + encodeURIComponent('6B|2|2')),
  W('02-leave-6-committed-vice', 'role=vice&flow=leave&step=committed&plans=flat'),
  W('02-leave-7-head-exceptions', 'role=head&flow=leave&step=submitted&plans=flat&sel=' + encodeURIComponent('9B|2|3')),
  W('02-leave-7b-head-exception-popup', 'role=head&flow=leave&step=submitted&plans=flat&open=1&sel=' + encodeURIComponent('9B|2|3')),
  W('02-leave-8-teacher-committed', 'role=teacher&flow=leave&step=committed&detail=current&pref=1&note=1'),
  W('02-leave-9-head-open-slots', 'role=head&flow=leave&step=idle&view=leave'),
  W('02-leave-9b-head-picked', 'role=head&flow=leave&step=idle&view=leave&picked=1'),
  // Sửa theo review UX: đơn sửa được, rút / hủy, giấy khám, trả lại tổ trưởng, duyệt một phần, lời nhờ, xem lịch lớp
  W('03-ux-1-teacher-draft-edit', 'role=teacher&flow=leave&step=draft&detail=current&day=1'),
  W('03-ux-2-teacher-submitted-detail', 'role=teacher&flow=leave&step=submitted&detail=current&cert=1'),
  W('03-ux-3-vice-partial', 'role=vice&flow=leave&step=submitted'),
  W('03-ux-4-head-returned', 'role=head&flow=leave&step=submitted&ret=1'),
  W('03-ux-5-head-held', 'role=head&flow=leave&step=committed&held=1&picked=1'),
  W('03-ux-6-vice-cancel', 'role=vice&flow=leave&step=committed&cancel=1'),
  W('03-ux-7-head-ask', 'role=head&flow=leave&step=idle&view=leave&cover=declined&ask=1'),
  W('03-ux-8-teacher-peek', 'role=teacher&view=timetable&peek=6D'),
  W('03-ux-9-teacher-withdrawn', 'role=teacher&flow=leave&step=idle&withdrawn=1'),
  // Bổ sung so với bản cũ
  W('04-add-1-login', 'login=1'),
  W('04-add-2-teacher-handover-makeup', 'role=teacher&flow=leave&step=committed&detail=current&mk=1&handover=draft'),
  W('04-add-3-teacher-todo', 'role=teacher&flow=leave&step=committed&mk=open&seen=1&view=approve'),
  W('04-add-4-teacher-exempt', 'role=teacher&view=approve&cover=exempt'),
  W('04-add-5-head-exempt-today', 'role=head&flow=leave&step=idle&view=leave&cover=exempt'),
  W('04-add-6-head-noshow', 'role=head&flow=leave&step=idle&view=leave&noshow=1'),
  W('04-add-7-vice-audit', 'role=vice&view=audit&flow=leave&step=committed&cover=declined&ask=1'),
  W('04-add-8-admin-change', 'role=admin&flow=import&step=applied&change=proposed'),
  W('04-add-9-forbidden', 'role=teacher&view=audit'),
  W('04-add-10-chat-confirm', 'role=teacher&flow=leave&step=draft&confirm=submit'),
  M('04-add-m1-login', 'login=1'),
  W('04-add-11-principal-approve', 'role=principal&flow=leave&step=submitted'),
  W('04-add-12-principal-audit', 'role=principal&view=audit&flow=leave&step=committed'),
  M('04-add-m2-teacher-todo', 'role=teacher&flow=leave&step=committed&mk=open&seen=1&view=approve'),
  M('03-ux-m1-vice-partial', 'role=vice&flow=leave&step=submitted'),
  M('03-ux-m2-teacher-peek', 'role=teacher&view=timetable&peek=6D'),
  W('03-cover-7-head-declined-needs-person', 'role=head&view=leave&cover=declined'),
  W('05-now-break-0840', 'role=teacher&view=overview&now=08:40'),
  W('05-now-after-school', 'role=teacher&view=overview&now=17:30'),
  M('05-now-mobile-week', 'role=teacher&view=overview&now=09:12', { tall: true }),
  M('02-leave-1-teacher-idle', 'role=teacher&flow=leave&step=idle'),
  M('02-leave-2-teacher-chat-sheet', 'role=teacher&flow=leave&step=draft&chat=1'),
  M('02-leave-3-teacher-draft', 'role=teacher&flow=leave&step=draft', { tall: true }),
  M('02-leave-3b-teacher-detail', 'role=teacher&flow=leave&step=draft&detail=current&pref=1'),
  M('02-leave-4-vice-submitted', 'role=vice&flow=leave&step=submitted&sel=' + encodeURIComponent('9B|2|3'), { tall: true }),
  M('02-leave-5-vice-committed', 'role=vice&flow=leave&step=committed', { tall: true }),
  M('02-leave-6-head-exceptions', 'role=head&flow=leave&step=submitted', { tall: true }),
  // 3. Giáo viên dạy thay trên điện thoại
  W('03-cover-0-teacher-overview-notice', 'role=teacher&view=overview&cover=pending'),
  W('03-cover-1-approve-page', 'role=teacher&view=approve&cover=pending'),
  W('03-cover-2-teacher-accepted', 'role=teacher&view=approve&cover=accepted'),
  W('03-cover-3-decline-dialog', 'role=teacher&view=approve&cover=asking'),
  W('03-cover-6-teacher-history', 'role=teacher&view=inbox&cover=accepted&sel=coverReq'),
  W('03-cover-4-teacher-timetable-accepted', 'role=teacher&view=timetable&cover=accepted'),
  W('03-cover-5-head-inbox-declined', 'role=head&view=inbox&cover=declined&sel=coverReq'),
  M('03-cover-0-overview-notice', 'role=teacher&view=overview&cover=pending', { tall: true }),
  M('03-cover-1-approve', 'role=teacher&view=approve&cover=pending', { tall: true }),
  M('03-cover-2-accepted', 'role=teacher&view=approve&cover=accepted', { tall: true }),
  M('03-cover-3-decline-sheet', 'role=teacher&view=approve&cover=asking'),
  M('03-cover-4-conflict', 'role=teacher&view=approve&state=conflict', { tall: true }),
  // 4. Nhập file (quản trị, web)
  W('04-import-1-idle', 'flow=import&step=idle'),
  W('04-import-2-reading', 'flow=import&step=reading'),
  W('04-import-3-review', 'flow=import&step=review'),
  W('04-import-4-applied', 'flow=import&step=applied'),
  M('04-import-mobile-notice', 'role=admin&view=import'),
  // 5. Hộp yêu cầu, báo cáo
  W('05-inbox-vice', 'role=vice&flow=leave&step=submitted&view=inbox'),
  W('05-inbox-head', 'role=head&flow=leave&step=submitted&view=inbox'),
  W('05-report', 'role=vice&view=report'),
  W('05-timetable-by-class', 'role=vice&view=timetable&week=1&flow=leave&step=draft'),
  M('05-timetable', 'role=teacher&view=timetable', { tall: true }),
  // Trạng thái đặc biệt
  W('06-state-loading-leave', 'role=vice&flow=leave&step=submitted&state=loading'),
  W('06-state-loading-overview', 'role=head&view=overview&state=loading'),
  W('06-state-empty-inbox', 'role=head&view=inbox&state=empty'),
  W('06-state-empty-leave', 'role=vice&flow=leave&step=idle&view=leave'),
  W('06-state-agent-error-teacher', 'role=teacher&flow=leave&step=idle&state=agentError'),
  W('06-state-agent-error-head-working-view', 'role=head&flow=leave&step=submitted&state=agentError&plans=flat'),
  W('06-state-conflict-vice', 'role=vice&flow=leave&step=submitted&state=conflict&plans=flat'),
  W('06-state-conflict-inbox', 'role=head&flow=leave&step=submitted&view=inbox&state=conflict&sel=today'),
  M('06-state-loading', 'role=teacher&view=overview&state=loading'),
  M('06-state-empty', 'role=vice&flow=leave&step=idle&view=leave'),
  M('06-state-agent-error', 'role=teacher&flow=leave&step=idle&state=agentError'),
  M('06-state-conflict', 'role=vice&flow=leave&step=submitted&state=conflict'),
  // Dự phòng truy cập
  W('07-fallback-reduced-transparency', 'role=vice&flow=leave&step=submitted&plans=flat', { media: { 'prefers-reduced-transparency': 'reduce' }, force: 'transparency' }),
  W('07-fallback-reduced-motion-coverflow', 'role=vice&flow=leave&step=submitted&plans=cover&open=1', { media: { 'prefers-reduced-motion': 'reduce' }, force: 'motion' }),
  M('07-fallback-reduced-transparency', 'role=teacher&flow=leave&step=draft&chat=1', { force: 'transparency' }),
]

const only = process.argv[2]
const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome-stable', args: ['--no-sandbox'] })
const manifest = []

async function audit(page, mobile) {
  return page.evaluate((mobile) => {
    const out = { hscroll: document.documentElement.scrollWidth > innerWidth + 1, clipped: [], small: 0 }
    for (const el of document.querySelectorAll('body *')) {
      const cs = getComputedStyle(el)
      if (cs.display === 'none' || cs.visibility === 'hidden' || !el.offsetParent && cs.position !== 'fixed') continue
      if (el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0 && !el.closest('.sr-only') && !el.classList.contains('sr-only') && !/auto|scroll/.test(cs.overflowX) && !['svg', 'path'].includes(el.tagName.toLowerCase())) {
        out.clipped.push(`${el.tagName.toLowerCase()}.${String(el.className).split(' ').slice(0, 3).join('.')}`)
      }
      if (mobile && (el.tagName === 'BUTTON' || el.tagName === 'A' || el.tagName === 'SELECT' || el.getAttribute('role') === 'radio' || el.tagName === 'SUMMARY') && el.getBoundingClientRect().height > 0 && el.getBoundingClientRect().height < 43.5 && !el.closest('[role=gridcell]')) out.small++
    }
    out.clipped = [...new Set(out.clipped)].slice(0, 6)
    return out
  }, mobile)
}

for (const sh of SHOTS) {
  if (only && !sh.name.includes(only)) continue
  const ctx = await browser.newContext({ viewport: { width: sh.w, height: sh.h }, deviceScaleFactor: sh.mobile ? 2 : 1, isMobile: !!sh.mobile, hasTouch: !!sh.mobile, reducedMotion: sh.media?.['prefers-reduced-motion'] ?? 'no-preference' })
  const page = await ctx.newPage()
  const errs = []
  page.on('pageerror', (e) => errs.push(e.message))
  page.on('console', (m) => m.type() === 'error' && errs.push(m.text()))
  if (sh.media?.['prefers-reduced-transparency']) {
    const cdp = await ctx.newCDPSession(page)
    await cdp.send('Emulation.setEmulatedMedia', { features: Object.entries(sh.media).map(([name, value]) => ({ name, value })) })
  }
  await page.goto(`${BASE}?${Q}&${sh.qs}`, { waitUntil: 'networkidle' })
  if (sh.force) await page.evaluate((f) => document.documentElement.setAttribute(f === 'motion' ? 'data-force-reduced-motion' : 'data-force-reduced-transparency', 'true'), sh.force)
  await page.waitForTimeout(350)
  if (sh.tall) {
    const hh = await page.evaluate(() => Math.max(document.documentElement.scrollHeight, innerHeight))
    await page.setViewportSize({ width: sh.w, height: Math.min(hh, sh.mobile ? 1900 : 2600) })
    await page.waitForTimeout(250)
  }
  const a = await audit(page, sh.mobile)
  await page.screenshot({ path: `${OUT}${sh.name}.png` })
  manifest.push({ name: sh.name, width: sh.w, hscroll: a.hscroll, clipped: a.clipped, smallTargets: a.small, errors: errs.slice(0, 2) })
  console.log(sh.name.padEnd(52), a.hscroll ? 'HSCROLL' : '', a.clipped.length ? 'clip:' + a.clipped.join(' | ') : '', a.small ? `small:${a.small}` : '', errs.length ? 'ERR ' + errs[0] : '')
  await ctx.close()
}
fs.writeFileSync(`${OUT}manifest.json`, JSON.stringify(manifest, null, 1))
await browser.close()
