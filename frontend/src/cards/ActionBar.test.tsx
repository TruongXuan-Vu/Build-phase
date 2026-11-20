import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ActionBar from './ActionBar.tsx'
import { caseStateLabel, dateTimeLabel, initials, timeLabel } from './format.ts'
import type { CardAction } from './types.ts'

afterEach(() => vi.unstubAllGlobals())

const approve = (consequence: string): CardAction => ({
  id: 'approve',
  label: 'Duyệt đơn',
  kind: 'primary',
  method: 'POST',
  path: '/api/v1/cases/c1/decision',
  headers: null,
  body_template: { action: 'approve', version: 1 },
  inputs: [],
  confirm: { title: 'Duyệt đơn này?', consequence, irreversible: true },
  disabled_reason: null,
})

describe('ActionBar: bàn phím và hộp xác nhận', () => {
  it('mở hộp xác nhận thì focus vào hộp; Esc đóng và trả focus về nút đã bấm', async () => {
    const user = userEvent.setup()
    render(<ActionBar actions={[approve('Đơn chuyển sang bước bố trí.')]} onDone={() => {}} onReload={() => {}} />)
    const trigger = screen.getByRole('button', { name: 'Duyệt đơn' })
    await user.click(trigger)
    const dlg = screen.getByRole('alertdialog', { name: 'Duyệt đơn này?' })
    expect(dlg).toHaveFocus()
    // Hàng nút ẩn đi: chỉ còn nút xác nhận trong hộp, không có bản sao thứ hai của "Duyệt đơn".
    expect(screen.getAllByRole('button', { name: 'Duyệt đơn' })).toHaveLength(1)
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Duyệt đơn' })).toHaveFocus()
  })

  it('không nối "Không hoàn tác được" lần hai khi server đã viết sẵn', async () => {
    const user = userEvent.setup()
    const { rerender } = render(
      <ActionBar actions={[approve('Đơn được duyệt. Không hoàn tác được.')]} onDone={() => {}} onReload={() => {}} />,
    )
    await user.click(screen.getByRole('button', { name: 'Duyệt đơn' }))
    const once = within(screen.getByRole('alertdialog')).getByText(/Không hoàn tác được/)
    expect(once.textContent?.match(/Không hoàn tác được/g)).toHaveLength(1)
    rerender(<ActionBar actions={[approve('Đơn được duyệt.')]} onDone={() => {}} onReload={() => {}} />)
    expect(within(screen.getByRole('alertdialog')).getByText(/Không hoàn tác được/)).toBeInTheDocument()
  })

  it('nút khóa hiện lý do bằng chữ, trừ khi các dòng của thẻ đã nêu lý do', () => {
    const locked: CardAction = { ...approve('x'), disabled_reason: 'Tổ trưởng không duyệt đơn.' }
    const { unmount } = render(<ActionBar actions={[locked]} onDone={() => {}} onReload={() => {}} />)
    expect(screen.getByText('Tổ trưởng không duyệt đơn.', { exact: false })).toBeInTheDocument()
    unmount()
    render(<ActionBar actions={[locked]} onDone={() => {}} onReload={() => {}} reasonsInRows={['approve']} />)
    expect(screen.queryByText('Tổ trưởng không duyệt đơn.', { exact: false })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Duyệt đơn' })).toHaveAccessibleDescription('Tổ trưởng không duyệt đơn.')
  })
})

describe('định dạng hiển thị', () => {
  it('chữ viết tắt bỏ phần trong ngoặc', () => {
    expect(initials('Giáo viên Mẫu (Toán, A)')).toBe('VM') // hai từ cuối còn lại: "viên Mẫu"
    expect(initials('Nguyễn Văn An')).toBe('VA')
    expect(initials('')).toBe('?')
  })

  it('ngày giờ dạng dd/mm, không có dấu gạch', () => {
    const iso = '2026-11-17T01:35:00Z'
    const now = new Date('2026-11-18T05:00:00Z')
    expect(timeLabel(iso, now)).toBe('08:35 17/11')
    expect(dateTimeLabel(iso)).toBe('08:35 17/11/2026')
  })

  it('nhãn trạng thái ca: có nhãn tiếng Việt, mã lạ thì không có', () => {
    expect(caseStateLabel('awaiting_approval')).toBe('Chờ duyệt')
    expect(caseStateLabel('khong_co')).toBeUndefined()
  })
})

describe('ActionBar: nút soạn bản nháp bàn giao', () => {
  it('trả về thẻ handover_draft thì báo cha và MỞ KHÓA nút (chưa ghi gì)', async () => {
    const user = userEvent.setup()
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify({ type: 'handover_draft', id: 'case:c1/handover_draft' }), { status: 200 })),
    )
    const onDone = vi.fn()
    const action: CardAction = {
      ...approve(''),
      id: 'handover',
      label: 'Bàn giao bài dạy',
      kind: 'secondary',
      path: '/api/v1/cases/c1/handover/draft',
      body_template: { text: '{{text}}' },
      inputs: [{ name: 'text', kind: 'note', label: 'Giáo án', required: true, default: null, options: null, min: null }],
      confirm: null,
    }
    render(<ActionBar actions={[action]} onDone={onDone} onReload={() => {}} />)
    await user.click(screen.getByRole('button', { name: 'Bàn giao bài dạy' }))
    await user.type(screen.getByLabelText(/Giáo án/), 'Tiết 1: Bài 5')
    await user.click(screen.getByRole('button', { name: 'Tiếp tục' }))
    await vi.waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(screen.getByRole('button', { name: 'Bàn giao bài dạy' })).toBeEnabled()
  })
})
