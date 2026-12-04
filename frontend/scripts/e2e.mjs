import assert from 'node:assert/strict'
import fs from 'node:fs'
import { fillLogin, launch, newPage, open, PHONE, signIn } from './browser.mjs'

const LLM_MS = 120_000
const ACCOUNT = { 'u-gv21': 'teacher', 'u-gv18': 'dept_head' }
const HANDOVER = 'Ôn tập chương 1'
const REQUESTER = 'Phan Mỹ Hiền'
const SHOTS = process.env.SHOTS
const problems = []
const browser = await launch()

let n = 0
async function step(page, name, run) {
  const from = Date.now()
  const result = await run()
  n += 1
  console.log(`${String(n).padStart(2)}. ${name} (${((Date.now() - from) / 1000).toFixed(1)} giây)`)
  if (SHOTS) {
    fs.mkdirSync(SHOTS, { recursive: true })
    await page.screenshot({ path: `${SHOTS}/e2e-${String(n).padStart(2, '0')}.png` })
  }
  return result
}

const confirmDialog = async (page) => page.getByRole('dialog').last().getByRole('button').last().click()
const person = async (account, options) => {
  const page = await newPage(browser, problems, account, options)
  await signIn(page, account)
  return page
}
const vn = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`

async function freeTeachingDay(page) {
  await open(page, 'timetable')
  for (let week = 0; week < 8; week++) {
    await page.getByRole('button', { name: 'Tuần sau', exact: true }).click()
    await page.waitForResponse((r) => r.url().includes('/timetable') && r.ok())
    await page.waitForTimeout(300)
    const days = await page.locator('[role=gridcell]').evaluateAll((cells) => {
      const out = {}
      for (const c of cells) {
        const d = (out[c.dataset.date] ??= { lessons: 0, changed: false })
        if (c.classList.contains('border')) d.lessons += 1
        if (c.dataset.status) d.changed = true
      }
      return Object.entries(out)
    })
    const free = days.filter(([, d]) => d.lessons > 0 && !d.changed).sort((a, b) => a[1].lessons - b[1].lessons)
    if (free.length) return free[0][0]
  }
  throw new Error('không còn ngày dạy nào chưa có đơn trong 8 tuần tới')
}

try {
  const teacher = await person('teacher')
  const day = await step(teacher, 'Giáo viên tìm một ngày có tiết, chưa có đơn', () => freeTeachingDay(teacher))

  const card = await step(teacher, `Nhờ Trợ lý xin nghỉ ngày ${vn(day)} bằng một câu, bản nháp mở ở băng chuyền Đơn của tôi`, async () => {
    const box = teacher.getByPlaceholder('Nhắn cho trợ lý')
    await box.fill(`Em xin nghỉ ốm ngày ${vn(day)} vì đi khám bệnh`)
    await box.press('Enter')
    const draft = teacher.locator('[data-testid=coverflow] [data-mine=draft]')
    await draft.waitFor({ timeout: LLM_MS })
    assert.match(await draft.innerText(), new RegExp(vn(day).slice(0, 5)))
    assert.equal(await teacher.locator('aside [data-card=leave_draft]').count(), 0)
    return draft
  })

  const caseId = await step(teacher, 'Mở bản nháp, tạo đơn bằng một nút rồi gửi duyệt', async () => {
    await card.click()
    await teacher.locator('[data-action=create_draft_run]').click()
    const own = teacher.locator('[data-card=own_request]').last()
    await own.waitFor()
    const id = await own.getAttribute('data-case')
    await own.locator('[data-action=submit]').click()
    await teacher.waitForTimeout(300)
    if ((await teacher.getByRole('dialog').count()) > 1) await confirmDialog(teacher)
    await own.getByText('Chờ duyệt', { exact: true }).first().waitFor()
    return id
  })
  await step(teacher, 'Viết ghi chú bàn giao ngay khi đơn còn chờ duyệt', async () => {
    const notes = teacher.locator(`[data-card=handover_notes][data-case="${caseId}"]`).last()
    const edits = notes.locator('[data-action^=handover_edit_]')
    await edits.first().waitFor()
    for (let i = 0; i < (await edits.count()); i++) {
      await edits.nth(i).click()
      await teacher.getByRole('dialog').last().getByLabel(/Tên bài/).fill(HANDOVER)
      await confirmDialog(teacher)
      await notes.getByText(`Đã ghi ${i + 1}/`).waitFor()
    }
  })
  const request = `leave/${encodeURIComponent(`case:${caseId}`)}`

  const head = await person('dept_head')
  const chosen = await step(head, 'Tổ trưởng chọn người dự kiến cho từng tiết', async () => {
    await open(head, request)
    const plan = head.locator(`[data-card=period_plan][data-case="${caseId}"]`)
    const rows = plan.locator('li[data-period]')
    await rows.first().waitFor()
    const picked = []
    for (let i = 0; i < (await rows.count()); i++) {
      await rows.nth(i).locator('[data-action=pick]').click()
      const dialog = head.getByRole('dialog')
      const first = dialog.locator('[data-candidate]').first()
      const id = await first.getAttribute('data-candidate')
      if (id === 'other') {
        await head.keyboard.press('Escape')
        continue
      }
      const name = (await first.innerText()).split('\n')[0]
      await dialog.locator('[data-action=pick_save]').click()
      await rows.nth(i).getByText(`Dự kiến: ${name}`).waitFor()
      picked.push({ id, name })
    }
    assert.ok(picked.length, 'không tiết nào có người gợi ý')
    return picked
  })

  const approver = await person('bgh')
  await step(approver, 'Phó hiệu trưởng thấy ô đề xuất trên thời khóa biểu và duyệt', async () => {
    await open(approver, request)
    await approver.locator('[role=gridcell][data-status=proposed]').first().waitFor()
    assert.equal(await approver.locator('[role=gridcell][data-status=proposed]').count(), chosen.length)
    await approver.locator('[data-action=approve]').click()
    await confirmDialog(approver)
    await approver.locator('[role=gridcell][data-status=committed]').first().waitFor()
  })

  const sub = chosen[0]
  const substitute = await person(ACCOUNT[sub.id] ?? sub.id.replace('u-', ''), PHONE)
  await step(substitute, `${sub.name} thấy phân công trên điện thoại và xác nhận`, async () => {
    await open(substitute, 'todo')
    const mine = substitute.locator(`[data-card=assigned_to_me][data-case="${caseId}"]`)
    const confirms = mine.locator('[data-action^=cover_confirm]')
    await confirms.first().waitFor()
    await mine.getByText(HANDOVER).first().waitFor()
    for (let left = await confirms.count(); left > 0; left--) {
      await confirms.first().click()
      await confirmDialog(substitute)
      await substitute.waitForFunction(([id, want]) => document.querySelectorAll(`[data-case="${id}"] [data-action^=cover_confirm]`).length === want, [caseId, left - 1])
    }
  })

  await step(teacher, 'Người xin nghỉ thấy ai dạy từng tiết, không phải tải lại trang', async () => {
    await open(teacher, `mine/${caseId}`)
    const own = teacher.getByRole('dialog').locator(`[data-card=own_request][data-case="${caseId}"]`)
    for (const { name } of chosen) await own.getByText(name).first().waitFor({ timeout: 20_000 })
    await teacher.keyboard.press('Escape')
    await teacher.getByRole('dialog').waitFor({ state: 'detached' })
    await teacher.locator(`[data-testid=coverflow] [data-mine="${caseId}"]`).waitFor()
  })

  await step(approver, 'Nhật ký ghi lại gửi, duyệt và xác nhận', async () => {
    await open(approver, 'audit')
    await approver.getByLabel('Tìm theo tên người hoặc hành động').fill(REQUESTER)
    for (const [action, who] of [['case.submit', REQUESTER], ['case.approve', null], ['cover.confirm', sub.name]]) {
      const row = approver.locator(`[data-audit="${action}"]`, { hasText: REQUESTER }).first()
      await row.waitFor()
      if (who) assert.ok((await approver.locator(`[data-audit="${action}"]`).allInnerTexts()).some((t) => t.includes(who)), `${action} không ghi ${who}`)
    }
  })

  await step(teacher, 'Đăng xuất thì về màn đăng nhập', async () => {
    await teacher.getByRole('button', { name: new RegExp(REQUESTER) }).click()
    await teacher.getByText('Đăng xuất', { exact: true }).click()
    await teacher.getByLabel('Email trường').waitFor()
  })

  await step(approver, 'Người khác đăng nhập trên cùng máy thì về trang đầu của họ, không mở trang của người trước', async () => {
    const leave = async () => {
      await approver.waitForLoadState('networkidle')
      await approver.getByRole('button', { name: /^(?!.*Thông báo).*(Phó hiệu trưởng|Giáo viên|Ban Giám hiệu)/ }).first().click()
      await approver.getByText('Đăng xuất', { exact: true }).click()
      await approver.getByLabel('Email trường').waitFor()
    }
    const landsHome = async () => {
      assert.equal(await approver.getByText('Trang này không dành cho vai trò của bạn').count(), 0)
      assert.equal(await approver.getByRole('navigation', { name: 'Các trang' }).locator('[aria-current=page]').innerText(), 'Tổng quan')
    }
    await open(approver, 'audit')
    await leave()
    await fillLogin(approver, 'teacher')
    await landsHome()
    await open(approver, 'todo')
    await leave()
    await fillLogin(approver, 'bgh')
    await landsHome()
  })

  assert.deepEqual(problems, [], 'có lỗi console hoặc yêu cầu hỏng')
  console.log(`Đạt: ${n} bước, không lỗi console, không yêu cầu nào hỏng.`)
} catch (e) {
  console.error(`Hỏng sau bước ${n}:`, e.message)
  if (problems.length) console.error(problems.join('\n'))
  if (SHOTS) for (const [i, c] of browser.contexts().entries()) await c.pages()[0]?.screenshot({ path: `${SHOTS}/e2e-hong-${i}.png` })
  process.exitCode = 1
} finally {
  await browser.close()
}
