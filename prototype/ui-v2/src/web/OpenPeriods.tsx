import { useState } from 'react'
import { createPortal } from 'react-dom'
import { useApi } from '../api/queries.ts'
import type { CardAction, OpenPeriod, TodayPeriod } from '../api/types.ts'
import { ActionBar } from '../cards/Actions'
import { pickKind, PickTeacher } from '../cards/PickTeacher'
import { fmtAt, fmtDay, vnClock } from '../data/dates'
import { subjectLook } from '../data/subjects'
import { useNow, usePeriodLabel } from '../state/school'
import { Icon } from '../ui/Icon'
import { Badge, Button, Dialog, type Tone } from '../ui/kit'
import { Loaded } from '../ui/Query'

export function useNames(): (id: string | null | undefined) => string {
  const { data } = useApi('/api/v1/users', { query: { limit: 200 } })
  return (id) => data?.find((u) => u.id === id)?.name ?? ''
}

type Reopened = NonNullable<OpenPeriod['reopened']>
function reopenedText(r: Reopened, by: string): string {
  const why = r.reason ? `: ${r.reason}` : ''
  if (r.kind === 'no_show') return `Người được phân công không có mặt, ${by || 'người điều phối'} báo lúc ${fmtAt(r.at)}${why}`
  if (r.kind === 'on_leave') return `${by || 'Người được phân công'} được duyệt nghỉ lúc ${fmtAt(r.at)}, cần người khác`
  return `${by || 'Người được phân công'} ${r.kind === 'declined' ? 'từ chối' : 'báo không dạy được'} lúc ${fmtAt(r.at)}${why}`
}

const coverAction = (periodId: string, id: string, label: string, title: string, consequence: string): CardAction => ({
  id, label, kind: 'secondary', method: 'POST', path: `/api/v1/cover/periods/${periodId}/${id}`, body_template: {}, inputs: [], confirm: { title, consequence, irreversible: true },
})

function untilText(startsAt: string, now: number) {
  const m = Math.round((new Date(startsAt).getTime() - now) / 60_000)
  return m <= 0 ? 'Tiết đang diễn ra' : m < 60 ? `Còn ${m} phút nữa vào tiết` : `Còn ${Math.floor(m / 60)} giờ ${m % 60} phút nữa vào tiết`
}

function PickForOpen({ item, onClose }: { item: OpenPeriod; onClose: () => void }) {
  const q = useApi('/api/v1/threads/{thread_id}', { path: { thread_id: `case:${item.case_id}` } })
  for (const card of q.data?.cards ?? []) {
    const row = card.blocks.flatMap((b) => (b.type === 'period_rows' ? b.rows : [])).find((r) => r.period_id === item.period.id)
    const kind = row && pickKind(card, row)
    if (row && kind) return <PickTeacher card={card} row={row} kind={kind} onClose={onClose} />
  }
  return createPortal(
    <Dialog title="Phân công dạy thay" onClose={onClose} actions={<Button onClick={onClose}>Đóng</Button>}>
      <Loaded q={q} label="gợi ý người dạy thay">{() => <p>Tiết này không còn chờ người. Có thể người khác vừa xử lý.</p>}</Loaded>
    </Dialog>, document.body)
}

export function OpenPeriods() {
  const q = useApi('/api/v1/cover/open-periods')
  const period = usePeriodLabel()
  const { at } = useNow()
  const nameOf = useNames()
  const [open, setOpen] = useState<OpenPeriod | null>(null)
  return (
    <section className="surface p-4" aria-labelledby="os-h">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 id="os-h" className="mr-auto text-lg font-semibold">Tiết cần người</h2>
        {q.data && <Badge tone={q.data.length ? 'pending' : 'committed'}>{q.data.length ? `${q.data.length} tiết chưa có người` : 'Đã đủ người'}</Badge>}
      </div>
      <Loaded q={q} label="tiết cần người" height="h-24">{(items) => items.length === 0 ? <p className="text-[14px] text-ink-2">Mọi tiết đã duyệt trong tổ đều có người dạy.</p> : (
        <ul className="space-y-2">
          {items.map((x) => (
            <li key={x.period.id} data-open-period={x.period.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white px-3 py-2.5" style={{ borderLeft: `6px solid ${subjectLook(x.period.subject ?? '').dot}` }}>
              <div className="min-w-[220px] flex-1">
                <p className="text-[15px] font-semibold text-ink">Lớp {x.period.class_id} · {x.period.subject} · {x.period.period ? period(x.period.period) : 'cả buổi'} · {fmtDay(x.period.date)}</p>
                <p className="text-[13.5px] text-ink-2">{nameOf(x.requester_id)} nghỉ{x.reopened && `. ${reopenedText(x.reopened, nameOf(x.reopened.by))}`}</p>
                {x.urgent && !x.passed && <p className="mt-0.5 flex items-center gap-1 text-[13.5px] font-semibold text-danger"><Icon n="clock" size={14} />{untilText(x.starts_at, at)}</p>}
                {x.passed && <p className="mt-0.5 text-[13.5px] font-semibold text-warn-fg">Tiết đã qua mà chưa có người</p>}
              </div>
              {x.passed
                ? <ActionBar actions={[coverAction(x.period.id, 'self-study', 'Ghi nhận lớp tự học', 'Ghi nhận lớp đã tự học?', 'Tiết được ghi là lớp tự học và chuyển sang chờ người nghỉ hẹn dạy bù.')]} />
                : <Button v={x === items[0] ? 'primary' : 'secondary'} icon="users" data-action="open_assign" onClick={() => setOpen(x)}>{x.urgent ? 'Phân công (gấp)' : 'Phân công'}</Button>}
            </li>
          ))}
        </ul>
      )}</Loaded>
      {open && <PickForOpen item={open} onClose={() => setOpen(null)} />}
    </section>
  )
}

const DISPLAY: Record<string, [string, Tone]> = {
  taught: ['Đã dạy', 'committed'], in_progress: ['Đang dạy', 'info'], upcoming: ['Sắp dạy', 'neutral'],
  self_study: ['Lớp tự học', 'neutral'], needs_cover: ['Chưa có người', 'pending'], exemption_requested: ['Người dạy thay xin miễn', 'pending'],
}

export function TodayStatus({ mayReport }: { mayReport: boolean }) {
  const q = useApi('/api/v1/cover/today')
  const period = usePeriodLabel()
  const nameOf = useNames()
  const rows = q.data ?? []
  if (!q.error && !rows.length) return null
  const text = (x: TodayPeriod) => (x.display === 'upcoming' ? `Sắp dạy, vào lúc ${vnClock(x.starts_at).hhmm}` : DISPLAY[x.display]?.[0] ?? x.display)
  return (
    <section className="surface p-4" aria-labelledby="ts-h">
      <h2 id="ts-h" className="mb-2 text-lg font-semibold">Dạy thay hôm nay</h2>
      <Loaded q={q} label="tình trạng hôm nay" height="h-16">{() => (
        <ul className="space-y-2">
          {rows.map((x) => (
            <li key={x.period.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white px-3 py-2.5">
              <p className="min-w-[220px] flex-1 text-[15px] text-ink"><b>Lớp {x.period.class_id} · {x.period.period ? period(x.period.period) : ''}</b><span className="block text-[13.5px] text-ink-2">{x.teacher_id ? `Dạy thay: ${nameOf(x.teacher_id) || 'giáo viên được phân công'}` : x.period.subject}</span></p>
              <Badge tone={DISPLAY[x.display]?.[1] ?? 'neutral'}>{text(x)}</Badge>
              {mayReport && x.teacher_id && <ActionBar actions={[coverAction(x.period.id, 'no-show', 'Báo người thay vắng', 'Báo người dạy thay không có mặt?', 'Tiết quay lại mục Tiết cần người để bạn chọn người khác. Người được phân công và Nhật ký đều thấy.')]} />}
            </li>
          ))}
        </ul>
      )}</Loaded>
    </section>
  )
}
