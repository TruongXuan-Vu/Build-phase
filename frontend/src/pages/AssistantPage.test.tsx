import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { applyEvent, EMPTY, type Conversation } from '../assistant/chat.ts'
import { loadCardFixture } from '../cards/fixtures.ts'
import { clearSession } from '../lib/session.ts'
import { DEPT_HEAD, PRINCIPAL, TEACHER, jsonRes, loginRoutes, renderApp, stubBackend } from '../test/helpers.tsx'

function sse(events: [string, unknown][]): Response {
  const text = events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join('')
  return new Response(text, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

beforeEach(() => clearSession())

async function signIn(email: string) {
  renderApp('/login')
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('Email'), email)
  await user.type(screen.getByLabelText('Mật khẩu'), 'pw')
  await user.click(screen.getByRole('button', { name: 'Đăng nhập' }))
  await screen.findByTestId('current-user')
  return user
}
afterEach(() => {
  vi.unstubAllGlobals()
  clearSession()
})

describe('applyEvent (mục 7)', () => {
  it('chỉ status có step thành bước, token stream bản nháp, done thay bằng câu đã kiểm, error bật cờ LLM lỗi', () => {
    let conv: Conversation = { ...EMPTY, busy: true, messages: [{ id: 'a', from: 'ai', text: '', at: '' }] }
    conv = applyEvent(conv, 'a', { event: 'meta', data: { session_id: 's1' } }).conv
    conv = applyEvent(conv, 'a', { event: 'status', data: { text: 'Đang hiểu câu hỏi' } }).conv
    const step = 'Xem đơn chờ bạn duyệt: Hiện không có đơn nào chờ bạn duyệt.'
    conv = applyEvent(conv, 'a', { event: 'status', data: { text: step, step: true } }).conv
    conv = applyEvent(conv, 'a', { event: 'status', data: { text: step, step: true } }).conv // trùng: không nhân đôi
    conv = applyEvent(conv, 'a', { event: 'status', data: { text: 'Đang soạn câu trả lời' } }).conv
    conv = applyEvent(conv, 'a', { event: 'token', data: { text: 'Hiện ' } }).conv
    conv = applyEvent(conv, 'a', { event: 'token', data: { text: 'chưa có' } }).conv
    expect(conv.messages[0]).toMatchObject({ text: 'Hiện chưa có', status: 'Đang soạn câu trả lời', steps: [step] })
    const done = applyEvent(conv, 'a', { event: 'done', data: { response: 'Xong', citations: [] } })
    expect(done.conv.sessionId).toBe('s1')
    expect(done.conv.messages[0]).toMatchObject({ text: 'Xong', steps: [step], status: undefined })
    expect(done.conv.busy).toBe(false)
    expect(applyEvent(conv, 'a', { event: 'error', data: { message: 'x' } }).llmDown).toBe(true)
  })
})

describe('Trang Trợ lý (T-037)', () => {
  it('gửi tin nhắn: hiện câu trả lời và thẻ nháp đơn từ stream', async () => {
    const draft = loadCardFixture('leave_draft_ready').cards[0]
    stubBackend(
      loginRoutes(TEACHER, {
        'POST /chat/stream': () =>
          sse([
            ['meta', { session_id: 's1' }],
            ['status', { text: 'Đang soạn nháp đơn' }],
            ['card', { card: draft }],
            ['done', { session_id: 's1', response: 'Mình đã soạn nháp, bạn xem lại rồi bấm gửi.', citations: [] }],
          ]),
      }),
    )
    const user = await signIn('t@demo.vn')
    await user.type(await screen.findByLabelText('Nhắn trợ lý'), 'Xin nghỉ ốm ngày mai vì sốt{Enter}')
    expect(await screen.findByText('Mình đã soạn nháp, bạn xem lại rồi bấm gửi.')).toBeInTheDocument()
    expect(screen.getByRole('article', { name: draft.title })).toBeInTheDocument()
    expect(screen.queryByText('Trợ lý tạm thời không trả lời được.')).not.toBeInTheDocument()
  })

  it('LLM lỗi giữa chừng: banner nói thẻ và nút vẫn dùng được', async () => {
    stubBackend(
      loginRoutes(TEACHER, {
        'POST /chat/stream': () => sse([['error', { message: 'Trợ lý tạm thời không trả lời được.' }]]),
      }),
    )
    const user = await signIn('t@demo.vn')
    await user.type(await screen.findByLabelText('Nhắn trợ lý'), 'Chào{Enter}')
    const banners = await screen.findAllByRole('status')
    expect(banners.some((b) => /Thẻ đơn, phương án và nút duyệt vẫn\s+dùng được/.test(b.textContent ?? ''))).toBe(true)
  })

  it('thanh bên nhóm luồng theo việc; bấm luồng thì mở thẻ của luồng đó', async () => {
    const detail = loadCardFixture('period_plan_with_suggestions')
    stubBackend(
      loginRoutes(DEPT_HEAD, {
        'GET /threads': () => jsonRes([{ ...detail.thread, group: 'need_action', unread: true }]),
        [`GET /threads/${encodeURIComponent(detail.thread.id)}`]: () => jsonRes(detail),
      }),
    )
    const user = await signIn('d@demo.vn')
    const nav = within(await screen.findByRole('navigation', { name: 'Các cuộc trò chuyện' }))
    await user.click(await nav.findByRole('button', { name: new RegExp(detail.thread.title) }))
    const plan = detail.cards.find((c) => c.type === 'period_plan')!
    expect(await screen.findByRole('article', { name: plan.title })).toBeInTheDocument()
  })

  it('nhắn khi đang mở luồng của một ca thì gửi kèm id luồng; cuộc trò chuyện mới thì không', async () => {
    const detail = loadCardFixture('own_request_draft')
    const bodies: Record<string, unknown>[] = []
    stubBackend(
      loginRoutes(TEACHER, {
        'GET /threads': () => jsonRes([{ ...detail.thread, group: 'need_action', unread: false }]),
        [`GET /threads/${encodeURIComponent(detail.thread.id)}`]: () => jsonRes(detail),
        'POST /chat/stream': (init) => {
          bodies.push(JSON.parse(String(init?.body)))
          return sse([['done', { session_id: `s${bodies.length}`, response: `Trả lời ${bodies.length}`, citations: [] }]])
        },
      }),
    )
    const user = await signIn('t@demo.vn')
    await user.type(await screen.findByLabelText('Nhắn trợ lý'), 'Chào{Enter}')
    await screen.findByText('Trả lời 1')
    const nav = within(screen.getByRole('navigation', { name: 'Các cuộc trò chuyện' }))
    await user.click(await nav.findByRole('button', { name: new RegExp(detail.thread.title) }))
    await screen.findByRole('article', { name: detail.cards[0].title })
    await user.type(screen.getByLabelText('Nhắn trợ lý'), 'Đơn này đang ở bước nào?{Enter}')
    await screen.findByText('Trả lời 2')
    expect(bodies).toEqual([
      { message: 'Chào' },
      { message: 'Đơn này đang ở bước nào?', viewing_thread_id: detail.thread.id },
    ])
  })

  it('bản nháp thiếu trường: sửa ngay trên thẻ rồi tạo đơn, không phải nhắn lại cho trợ lý', async () => {
    const draft = loadCardFixture('leave_draft_missing_fields').cards[0]
    const posted: Record<string, unknown>[] = []
    stubBackend(
      loginRoutes(TEACHER, {
        'POST /chat/stream': () =>
          sse([
            ['card', { card: draft }],
            ['done', { session_id: 's1', response: 'Đã soạn bản nháp, còn thiếu ngày và lý do.', citations: [] }],
          ]),
        'POST /cases': (init) => {
          posted.push(JSON.parse(String(init?.body)))
          return jsonRes({ id: 'c9' }, 201)
        },
      }),
    )
    const user = await signIn('t@demo.vn')
    await user.type(await screen.findByLabelText('Nhắn trợ lý'), 'Tôi muốn xin nghỉ{Enter}')
    const card = within(await screen.findByRole('article', { name: draft.title }))
    expect(card.getByRole('button', { name: 'Tạo đơn nháp' })).toBeDisabled()
    await user.click(card.getByRole('button', { name: 'Sửa rồi tạo đơn nháp' }))
    await user.selectOptions(card.getByLabelText(/Loại nghỉ/), 'Nghỉ ốm')
    await user.type(card.getByLabelText(/Từ ngày/), '2026-11-23')
    await user.type(card.getByLabelText(/Đến ngày/), '2026-11-24')
    await user.type(card.getByLabelText(/Lý do/), 'Sốt')
    await user.click(card.getByRole('button', { name: 'Tiếp tục' }))
    expect(await screen.findByText('Đã tạo đơn nháp. Kiểm tra rồi bấm Gửi duyệt.')).toBeInTheDocument()
    expect(posted).toEqual([
      { leave_type: 'sick', date_from: '2026-11-23', date_to: '2026-11-24', reason: 'Sốt', urgent: false },
    ])
  })

  it('sang trang khác rồi quay lại Trợ lý: hội thoại vẫn còn', async () => {
    stubBackend(
      loginRoutes(PRINCIPAL, {
        'POST /chat/stream': () => sse([['done', { session_id: 's1', response: 'Tuần này có 1 người nghỉ.', citations: [] }]]),
        'GET /audit': () => jsonRes({ items: [], next_before_id: null }),
      }),
    )
    const user = await signIn('p@demo.vn')
    await user.type(await screen.findByLabelText('Nhắn trợ lý'), 'Ai nghỉ tuần này?{Enter}')
    await screen.findByText('Tuần này có 1 người nghỉ.')
    await user.click(screen.getByRole('link', { name: 'Nhật ký thay đổi' }))
    await screen.findByRole('heading', { name: 'Nhật ký thay đổi' })
    expect(screen.queryByText('Tuần này có 1 người nghỉ.')).not.toBeInTheDocument()
    await user.click(screen.getAllByRole('link', { name: /Điều phối/ })[0])
    expect(await screen.findByText('Tuần này có 1 người nghỉ.')).toBeInTheDocument()
    expect(screen.getByText('Ai nghỉ tuần này?')).toBeInTheDocument()
  })
})
