import type { ReactNode } from 'react'
import { TONE_BADGE, fullDate, periodWhat, periodWhen, timeLabel } from './format.ts'
import type { Block, PeriodRow } from './types.ts'

function Section({ title, children }: { title: string | null; children: ReactNode }) {
  return (
    <div className="border-t border-border px-4 py-3">
      {title && <p className="m-0 mb-2 text-xs font-medium text-muted-foreground">{title}</p>}
      {children}
    </div>
  )
}


/** Người dạy hiển thị của một dòng: người đang dạy, không có thì người được đề xuất, hoặc dạy bù. */
function rowTeacher(row: PeriodRow): { text: string; muted: boolean; proposed: boolean } {
  if (row.current_teacher) return { text: row.current_teacher.name, muted: false, proposed: false }
  if (row.makeup_date) return { text: `Dạy bù ${fullDate(row.makeup_date)}`, muted: false, proposed: false }
  if (row.proposal?.teacher) return { text: `Đề xuất: ${row.proposal.teacher.name}`, muted: false, proposed: true }
  if (row.proposal) return { text: 'Đề xuất: dạy bù', muted: false, proposed: true }
  return { text: 'Chưa có người', muted: true, proposed: false }
}

export function PeriodRowView({ row, children }: { row: PeriodRow; children?: ReactNode }) {
  const who = rowTeacher(row)
  const why = row.exemption_reason
    ? `Xin miễn: ${row.exemption_reason}`
    : who.proposed
      ? row.proposal?.reason
      : (row.done_disabled_reason ?? undefined)
  return (
    // Thẻ hẹp (điện thoại, cột giữa ở laptop nhỏ): ngày ở trên, người dạy bên dưới, nhãn trạng thái dưới cùng.
    // Thẻ rộng (@xl): ba cột ngày | người dạy | nhãn. Dùng container query nên theo bề rộng của thẻ, không theo màn hình.
    <li className="grid grid-cols-[minmax(0,1fr)] gap-x-3 gap-y-1 border-t border-border py-2.5 first:border-t-0 @xl:grid-cols-[7rem_minmax(0,1fr)_auto]">
      <span className="text-xs leading-5 text-muted-foreground @xl:pt-px">{periodWhen(row)}</span>
      <span className="min-w-0">
        <span className={`block font-medium ${who.muted ? 'text-muted-foreground' : ''}`}>
          {who.text}
          {periodWhat(row) && <span className="font-normal text-muted-foreground"> · {periodWhat(row)}</span>}
        </span>
        {why && <span className="block text-sm leading-5 text-muted-foreground">{why}</span>}
        {children}
      </span>
      <span className="flex flex-wrap items-center gap-1 @xl:justify-end @xl:self-start">
        {row.tag && (
          <span
            className={`rounded border px-1.5 text-xs leading-5 ${row.tag.code === 'makeup' ? TONE_BADGE.neutral : TONE_BADGE.warning}`}
          >
            {row.tag.label}
          </span>
        )}
        <span className={`rounded border px-1.5 text-xs leading-5 ${TONE_BADGE.neutral}`}>
          {row.status.label}
        </span>
      </span>
    </li>
  )
}

export function BlockView({ block }: { block: Block }) {
  switch (block.type) {
    case 'facts':
      return (
        <Section title={block.title}>
          <dl className="m-0 grid grid-cols-1 gap-x-6 gap-y-3 @md:grid-cols-2">
            {block.rows.map((r) => (
              <div key={r.label}>
                <dt className="text-xs text-muted-foreground">{r.label}</dt>
                <dd className="m-0 font-medium">{r.value}</dd>
              </div>
            ))}
          </dl>
        </Section>
      )
    case 'period_rows':
      return (
        <Section title={block.title}>
          <ul className="m-0 list-none p-0">
            {block.rows.map((r) => (
              <PeriodRowView key={r.period_id} row={r} />
            ))}
          </ul>
          {block.rows.find((r) => r.proposal?.ranking_note)?.proposal?.ranking_note && (
            <p className="mt-2 text-xs text-muted-foreground">
              {block.rows.find((r) => r.proposal?.ranking_note)?.proposal?.ranking_note}
            </p>
          )}
        </Section>
      )
    case 'checks':
      return (
        <Section title={block.title}>
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {block.items.map((k, i) => (
              <li key={i} className="flex gap-2">
                <span
                  aria-label={k.level === 'warn' ? 'Cần lưu ý' : 'Đạt'}
                  className={`mt-0.5 inline-flex h-4 w-4 flex-none items-center justify-center rounded-full border text-[10px] font-bold ${
                    k.level === 'warn' ? 'border-waiting bg-waiting/15 text-warn' : 'border-success bg-success/10 text-success'
                  }`}
                >
                  {k.level === 'warn' ? '!' : '✓'}
                </span>
                <span>
                  <span className="font-medium">{k.title}</span>
                  <br />
                  <span className="text-muted-foreground">{k.result}</span>
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )
    case 'citation':
      return (
        <Section title="Trích dẫn">
          <p className="m-0">
            <strong className="font-medium">{block.source}</strong>
            {block.verified ? ' · đã đối chiếu với văn bản gốc' : ' · chưa đối chiếu'}
          </p>
          <blockquote className="m-0 mt-1 border-l-2 border-border pl-3 text-muted-foreground">{block.quote}</blockquote>
        </Section>
      )
    case 'impact_notes':
      return (
        <Section title={block.title ?? 'Hệ quả nếu áp dụng'}>
          <ul className="m-0 list-disc pl-5 text-muted-foreground">
            {block.items.map((n, i) => (
              <li key={i} className={n.tone === 'warning' || n.tone === 'danger' ? 'text-warn' : ''}>
                {n.text}
              </li>
            ))}
          </ul>
        </Section>
      )
    case 'timeline':
      if (block.events.length === 0) return null
      return (
        <div className="border-t border-border px-4 py-2">
          <details>
            <summary className="flex min-h-11 items-center gap-1 text-xs font-medium text-muted-foreground md:min-h-8">
              <span className="chev inline-block transition-transform">›</span>
              {block.title ?? 'Diễn biến'} ({block.events.length})
            </summary>
            <ol className="m-0 mt-2 flex list-none flex-col gap-1 p-0">
              {block.events.map((e, i) => (
                <li key={i} className="flex gap-3 text-sm">
                  <span className="w-20 flex-none text-xs leading-5 text-muted-foreground">{timeLabel(e.at)}</span>
                  <span>{e.text}</span>
                </li>
              ))}
            </ol>
          </details>
        </div>
      )
    default:
      return null
  }
}
