import type { Card, PeriodRow } from '../api/types.ts'
import type { View } from '../state/nav.ts'

export interface Place { view: View; id: string; card: Card }

const rowsOf = (c: Card): PeriodRow[] => c.blocks.flatMap((b) => (b.type === 'period_rows' ? b.rows : []))

export function placesOf(cards: Card[], pages: View[]): Place[] {
  const cases = cards.filter((c) => c.case_id && c.type !== 'leave_draft')
  const threads = [...new Set(cases.map((c) => c.thread_id))].map((id) => cases.filter((c) => c.thread_id === id))
  const find = (cs: Card[], type: Card['type']) => cs.find((c) => c.type === type)
  const allCover = threads.every((cs) => find(cs, 'assigned_to_me'))
  return threads.flatMap((cs): Place[] => {
    const own = find(cs, 'own_request'), cover = find(cs, 'assigned_to_me')
    if (own && pages.includes('mine')) return [{ view: 'mine', id: own.case_id!, card: own }]
    const open = cover && rowsOf(cover).some((r) => r.status.code !== 'done')
    if (cover && open && pages.includes('todo') && (allCover || !pages.includes('leave'))) return [{ view: 'todo', id: cover.case_id!, card: cover }]
    const view = pages.includes('leave') && !cs.every((c) => c === cover) ? 'leave' : 'history'
    return pages.includes(view) ? [{ view, id: cs[0].thread_id, card: cs[0] }] : []
  })
}

export function landing(places: Place[]): { view: View; id?: string } | null {
  const [first] = places
  if (!first || places.some((p) => p.view !== first.view)) return null
  return { view: first.view, id: places.length === 1 ? first.id : undefined }
}
