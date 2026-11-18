import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { errRes, jsonRes, stubBackend } from '../test/helpers.tsx'
import CardView from './CardView.tsx'
import { fixturesOfType, loadCardFixture } from './fixtures.ts'
import type { Card, CardType } from './types.ts'

const card = (fixture: string, type: CardType): Card => loadCardFixture(fixture).cards.find((c) => c.type === type)!

afterEach(() => vi.unstubAllGlobals())

describe('CardView + ActionBar (T-017)', () => {
  it('vẽ được mọi fixture thẻ mà không lỗi, có tiêu đề và badge', () => {
    for (const type of ['own_request', 'pending_approval', 'period_plan', 'replan', 'assigned_to_me', 'makeup_pending', 'delegation_draft', 'leave_draft'] as CardType[]) {
      for (const name of fixturesOfType(type)) {
        const c = card(name, type)
        const { unmount } = render(<CardView card={c} onDone={() => {}} onReload={() => {}} />)
        expect(screen.getByRole('article', { name: c.title })).toHaveTextContent(c.badge.label)
        unmount()
      }
    }
  })

  it('nút có confirm: hỏi lại, "Đang lưu…" rồi "Đã lưu" và khóa mọi nút; gửi đúng body_template', async () => {
    let release: (r: Response) => void = () => {}
    const fetchMock = stubBackend({
      'POST /cases/case-1/assignment': () => new Promise<Response>((r) => (release = r)),
    })
    const onDone = vi.fn()
    const user = userEvent.setup()
    render(<CardView card={card('period_plan_with_suggestions', 'period_plan')} onDone={onDone} onReload={() => {}} />)
    await user.click(screen.getByRole('button', { name: 'Bố trí cả phương án' }))
    const dlg = screen.getByRole('alertdialog', { name: 'Bố trí theo phương án này?' })
    await user.click(within(dlg).getByRole('button', { name: 'Bố trí cả phương án' }))
    expect(await screen.findByRole('button', { name: 'Đang lưu…' })).toBeDisabled()
    release(jsonRes({ ok: true }))
    expect(await screen.findByRole('button', { name: 'Đã lưu' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Chuyển các tiết còn trống sang dạy bù' })).toBeDisabled()
    expect(onDone).toHaveBeenCalledOnce()
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      version: 3,
      assignments: [
        { period_id: 'p1', teacher_id: 'u-sub1' },
        { period_id: 'p2', teacher_id: 'u-sub1' },
        { period_id: 'p3', makeup_date: '2026-12-01' },
      ],
    })
  })

  it('409 version_conflict: báo người khác đã xử lý, nút Tải lại gọi onReload', async () => {
    stubBackend({ 'POST /cases/case-1/assignment': () => errRes(409, 'version_conflict', 'Ca đã được cập nhật.') })
    const onReload = vi.fn()
    const user = userEvent.setup()
    render(<CardView card={card('period_plan_with_suggestions', 'period_plan')} onDone={() => {}} onReload={onReload} />)
    await user.click(screen.getByRole('button', { name: 'Bố trí cả phương án' }))
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Bố trí cả phương án' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Người khác đã xử lý trước bạn')
    await user.click(within(alert).getByRole('button', { name: 'Tải lại' }))
    expect(onReload).toHaveBeenCalledOnce()
  })

  it('sửa từng tiết: chuyển một tiết sang dạy bù kèm ngày rồi gửi bảng đã sửa (T-024)', async () => {
    const fetchMock = stubBackend({ 'POST /cases/case-1/assignment': () => jsonRes({ ok: true }) })
    const user = userEvent.setup()
    render(<CardView card={card('period_plan_with_suggestions', 'period_plan')} onDone={() => {}} onReload={() => {}} />)
    await user.click(screen.getByRole('button', { name: 'Sửa từng tiết' }))
    const selects = screen.getAllByRole('combobox')
    await user.selectOptions(selects[1], '__makeup')
    const date = screen.getByLabelText(/^Ngày dạy bù .*Tiết/, { selector: `input:not([value='2026-12-01'])` })
    await user.type(date, '2026-12-04')
    await user.click(screen.getByRole('button', { name: 'Bố trí theo bảng đã sửa' }))
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Bố trí theo bảng đã sửa' }))
    await screen.findByRole('button', { name: 'Đã lưu' })
    const body = JSON.parse(String(fetchMock.mock.calls[0][1]?.body))
    expect(body.assignments[1]).toEqual({ period_id: 'p2', makeup_date: '2026-12-04' })
    expect(body.assignments[0]).toEqual({ period_id: 'p1', teacher_id: 'u-sub1' })
  })

  it('nút bị khóa hiện lý do server trả về', () => {
    const c = card('period_plan_admin_locked', 'period_plan')
    render(<CardView card={c} onDone={() => {}} onReload={() => {}} />)
    const locked = c.actions.find((a) => a.disabled_reason)!
    expect(screen.getByRole('button', { name: locked.label })).toBeDisabled()
    expect(screen.getAllByText(locked.disabled_reason!, { exact: false }).length).toBeGreaterThan(0)
  })
})
