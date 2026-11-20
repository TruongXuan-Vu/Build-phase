import { describe, expect, it } from 'vitest'

import { cardFixtures, fixturesOfType, loadCardFixture } from './fixtures.ts'
import type { Card, CardType } from './types.ts'

const TYPES: CardType[] = [
  'own_request',
  'pending_approval',
  'period_plan',
  'replan',
  'assigned_to_me',
  'makeup_pending',
  'delegation_draft',
  'leave_draft',
]

const allCards = (): Card[] => Object.values(cardFixtures).flatMap((d) => d.cards)

describe('fixture thẻ dùng chung với backend', () => {
  it('có fixture và mỗi fixture có hình dạng ThreadDetail', () => {
    expect(Object.keys(cardFixtures).length).toBeGreaterThanOrEqual(19)
    for (const [name, detail] of Object.entries(cardFixtures)) {
      expect(detail.thread.id, name).toMatch(/^(case|delegation|chat):/)
      expect(detail.cards.length, name).toBeGreaterThan(0)
      for (const card of detail.cards) {
        expect(card.thread_id, name).toBe(detail.thread.id)
        expect(card.id, name).toBe(`${card.thread_id}/${card.type}`)
        expect(card.title, name).not.toBe('')
      }
    }
  })

  it('đủ 7 loại thẻ, mỗi loại có một trạng thái bấm được và một trạng thái khóa', () => {
    for (const type of TYPES) {
      const actions = allCards()
        .filter((c) => c.type === type)
        .flatMap((c) => c.actions)
      expect(actions.some((a) => a.disabled_reason === null), `${type}: nút bấm được`).toBe(true)
      expect(actions.some((a) => a.disabled_reason !== null), `${type}: nút khóa`).toBe(true)
      expect(fixturesOfType(type).length).toBeGreaterThan(0)
    }
  })

  it('thẻ bàn giao bài dạy: nháp nhúng sẵn ghi chú kèm version, nút sửa từng tiết có version của ghi chú', () => {
    expect(fixturesOfType('handover_notes').length).toBeGreaterThan(0)
    const draft = loadCardFixture('handover_draft_ready').cards[0]
    const save = draft.actions.find((a) => a.id === 'confirm_handover')!
    const notes = save.body_template!.notes as { period_id: string; version: number }[]
    expect(notes.length).toBeGreaterThan(0)
    expect(notes.every((n) => typeof n.period_id === 'string' && typeof n.version === 'number')).toBe(true)
    expect(loadCardFixture('handover_draft_locked').cards[0].actions[0].disabled_reason).not.toBeNull()
    const own = loadCardFixture('own_request_with_handover').cards.find((c) => c.type === 'handover_notes')!
    expect(own.actions.every((a) => a.method === 'PATCH' && typeof a.body_template?.version === 'number')).toBe(true)
  })

  it('nút có đủ method, path đầy đủ và version trong body hoặc header', () => {
    for (const card of allCards()) {
      for (const a of card.actions) {
        expect(a.path, a.id).toMatch(/^\/api\/v1\//)
        const hasVersion = a.body_template?.version !== undefined || a.headers?.['If-Match'] !== undefined
        // tạo mới (ủy quyền, đơn nháp từ Trợ lý), nút soạn bản nháp bàn giao (không ghi) và nút lưu bàn giao (mỗi ghi chú mang
        // version riêng trong body.notes) không có phiên bản của ca để so
        const noCaseVersion = ['delegation_draft', 'leave_draft', 'handover_draft'].includes(card.type) || a.id === 'handover'
        if (!noCaseVersion) expect(hasVersion, `${card.type}/${a.id}`).toBe(true)
      }
    }
  })

  it('mọi chuỗi hiển thị là tiếng Việt, không lộ mã trạng thái hay tên công cụ', () => {
    const text = JSON.stringify(
      allCards().map((c) => [c.title, c.subtitle, c.badge.label, c.stamp?.text, c.actions.map((a) => [a.label, a.disabled_reason])]),
    )
    for (const leak of ['awaiting_', 'substitute_assigned', 'exemption_requested', 'makeup_pending', 'search_knowledge', 'send_email']) {
      expect(text).not.toContain(leak)
    }
  })

  it('người xin nghỉ không thấy lý do xin miễn của người thay', () => {
    const own = loadCardFixture('own_request_approved')
    expect(JSON.stringify(own)).not.toContain('Con ốm')
    for (const block of own.cards.flatMap((c) => c.blocks)) {
      if (block.type === 'period_rows') for (const row of block.rows) expect(row.exemption_reason).toBeNull()
    }
  })

  it('loadCardFixture trả bản sao và báo lỗi rõ khi sai tên', () => {
    const a = loadCardFixture('own_request_draft')
    a.cards[0].title = 'đã sửa'
    expect(loadCardFixture('own_request_draft').cards[0].title).not.toBe('đã sửa')
    expect(() => loadCardFixture('khong-co')).toThrow(/Không có fixture/)
  })
})
