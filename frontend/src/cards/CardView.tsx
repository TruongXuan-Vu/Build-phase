import { useState } from 'react'
import ActionBar, { type ActionResult } from './ActionBar.tsx'
import { BTN, FIELD } from './styles.ts'
import { BlockView, PeriodRowView } from './Blocks.tsx'
import { applyPlanEdits, choiceFromAssignments, rowCandidates, type RowChoice } from './fill.ts'
import { TONE_DOT, cardKind, periodWhat, periodWhen } from './format.ts'
import type { Card, CardAction, PeriodRow, PeriodRowsBlock } from './types.ts'

const FOOTNOTE: Partial<Record<string, string>> = {
  period_plan: 'Bố trí sửa lại được; mỗi người thay thấy việc trong mục Trợ lý của mình.',
  leave_draft: 'Chưa lưu cho tới khi bạn bấm.',
  handover_draft: 'Chưa lưu cho tới khi bạn bấm.',
}

function PlanEditor({
  rows,
  edits,
  setEdits,
  assignments,
}: {
  rows: PeriodRow[]
  edits: Record<string, RowChoice>
  setEdits: (e: Record<string, RowChoice>) => void
  assignments: { period_id: string; teacher_id?: string; makeup_date?: string | null }[]
}) {
  return (
    <div className="flex flex-col gap-3 border-t border-border px-4 py-3">
      <p className="m-0 text-xs text-muted-foreground">
        Mỗi tiết chỉ liệt kê người hệ thống đã lọc qua ràng buộc cứng của tiết đó. Chọn "Dạy bù" thì có thể chọn ngày dạy bù,
        không sớm hơn ngày của tiết.
      </p>
      {rows.map((row) => {
        const choice = edits[row.period_id] ?? choiceFromAssignments(assignments, row.period_id)
        const value = choice === null ? '' : choice.kind === 'makeup' ? '__makeup' : choice.teacherId
        const cands = rowCandidates(row)
        const id = `ed-${row.period_id}`
        if (!row.editable)
          return (
            <ul key={row.period_id} className="m-0 list-none p-0">
              <PeriodRowView row={row} />
            </ul>
          )
        return (
          <div key={row.period_id} className="grid gap-1 sm:grid-cols-[minmax(0,1fr)_minmax(0,16rem)] sm:items-start sm:gap-3">
            <label htmlFor={id} className="text-sm">
              <span className="block font-medium">
                {periodWhen(row)}
                {periodWhat(row) ? ` · ${periodWhat(row)}` : ''}
              </span>
              <span className="block text-xs text-muted-foreground">
                {cands.length ? `Đạt ràng buộc: ${cands.map((c) => c.name).join(', ')}` : 'Không có ai trống hợp lệ'}
              </span>
            </label>
            <div className="flex flex-col gap-1">
              <select
                id={id}
                className={`${FIELD} text-sm`}
                value={value}
                onChange={(e) =>
                  setEdits({
                    ...edits,
                    [row.period_id]:
                      e.target.value === '__makeup'
                        ? { kind: 'makeup', date: '' }
                        : { kind: 'teacher', teacherId: e.target.value },
                  })
                }
              >
                {value === '' && <option value="">Chưa chọn</option>}
                {cands.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
                <option value="__makeup">Dạy bù (chọn ngày)</option>
              </select>
              {choice?.kind === 'makeup' && (
                <label className="text-sm">
                  Ngày dạy bù
                  <input
                    type="date"
                    aria-label={`Ngày dạy bù ${periodWhen(row)}`}
                    min={row.date}
                    value={choice.date}
                    onChange={(e) => setEdits({ ...edits, [row.period_id]: { kind: 'makeup', date: e.target.value } })}
                    className={`${FIELD} mt-0.5 text-sm`}
                  />
                </label>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

/**
 * Một thẻ (docs/card-schema.md): đầu thẻ, các khối, thanh nút, dấu "ai đã làm". Không tự suy quyền: vẽ đúng nút server
 * trả về. Riêng `period_plan` có chế độ "Sửa từng tiết" (mục 4.2): đổi người ở dòng `editable` thì sửa
 * `assignments` của nút "Bố trí cả phương án" trước khi gửi.
 */
export default function CardView({
  card,
  onDone,
  onReload,
}: {
  card: Card
  onDone: (r: ActionResult) => void
  onReload: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [edits, setEdits] = useState<Record<string, RowChoice>>({})

  const planBlock = card.blocks.find((b): b is PeriodRowsBlock => b.type === 'period_rows')
  const assignPlan = card.actions.find((a) => a.id === 'assign_plan')
  const canEdit =
    card.type === 'period_plan' && !!planBlock?.rows.some((r) => r.editable) && !!assignPlan && assignPlan.disabled_reason === null
  const assignments = (assignPlan?.body_template?.assignments as { period_id: string }[] | undefined) ?? []

  let actions: CardAction[] = card.actions
  if (editing && assignPlan) {
    const edited = applyPlanEdits(assignPlan, edits)
    actions = [{ ...edited, label: 'Bố trí theo bảng đã sửa' }]
  }

  // Loại thẻ và tiêu đề khối không lặp lại điều tiêu đề đã nói ("Bạn được bố trí" / "Bạn được bố trí dạy thay cho ...").
  const kind = cardKind(card.type)
  const showKind = !card.title.toLowerCase().startsWith(kind.toLowerCase())
  const blocks = card.blocks.map((b) =>
    'title' in b && b.title && b.title.toLowerCase() === kind.toLowerCase() ? ({ ...b, title: null } as typeof b) : b,
  )
  // Thẻ người thay: nếu mọi dòng tiết đã tự nêu lý do chưa báo xong được thì nút "Báo đã dạy xong" không nhắc lại lần nữa.
  const reasonsInRows =
    card.type === 'assigned_to_me' && !!planBlock?.rows.length && planBlock.rows.every((r) => r.done_disabled_reason)
      ? ['report_done']
      : []

  const extra = canEdit ? (
    editing ? (
      <button
        type="button"
        className={BTN.secondary}
        onClick={() => {
          setEditing(false)
          setEdits({})
        }}
      >
        Hủy sửa
      </button>
    ) : (
      <button type="button" className={BTN.secondary} onClick={() => setEditing(true)}>
        Sửa từng tiết
      </button>
    )
  ) : undefined

  return (
    <article
      aria-label={card.title}
      className="@container scroll-mt-[4.5rem] animate-in md:scroll-mt-4 overflow-hidden rounded-lg border border-border bg-card shadow-xs"
      data-card-type={card.type}
      data-actionable={card.actions.some((a) => a.disabled_reason === null) ? 'true' : undefined}
    >
      <header className="flex items-start justify-between gap-3 px-4 py-3">
        <div className="min-w-0">
          {showKind && <p className="m-0 text-xs leading-5 font-medium text-muted-foreground">{kind}</p>}
          <h3 className="m-0 text-[15px] font-semibold leading-6">{card.title}</h3>
          {card.subtitle && <p className="m-0 text-sm text-muted-foreground">{card.subtitle}</p>}
        </div>
        <span className="inline-flex flex-none items-center gap-1.5 self-start rounded-full border border-border px-2 text-xs leading-5">
          <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${TONE_DOT[card.badge.tone] ?? TONE_DOT.neutral}`} />
          {card.badge.label}
        </span>
      </header>
      {blocks.map((b, i) =>
        editing && planBlock && b.type === 'period_rows' ? (
          <PlanEditor key={i} rows={planBlock.rows} edits={edits} setEdits={setEdits} assignments={assignments} />
        ) : (
          <BlockView key={i} block={b} />
        ),
      )}
      <ActionBar
        actions={actions}
        onDone={onDone}
        onReload={onReload}
        footnote={FOOTNOTE[card.type]}
        extra={extra}
        reasonsInRows={reasonsInRows}
      />
      {card.stamp && (
        <p className="m-0 flex items-center gap-2 border-t border-border bg-muted px-4 py-2 text-xs text-muted-foreground">
          <span aria-hidden="true">✓</span>
          {card.stamp.text}
        </p>
      )}
    </article>
  )
}
