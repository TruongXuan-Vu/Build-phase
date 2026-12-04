import { useEffect, useState } from 'react'
import { subjectLook } from '../data/subjects'
import { Icon } from './Icon'
import { Logo } from './kit'

const DAYS = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu']
const AWAY = 3
const WEEK = [
  ['', 'Văn 8B', 'Văn 7C', 'Văn 7C', 'Văn 9B'],
  ['Văn 7C', 'Văn 8B', '', 'Văn 6A', 'Văn 9B'],
  ['Văn 7C', 'Văn 9B', 'Văn 6A', '', ''],
  ['', 'Văn 9B', 'Văn 6A', '', ''],
]
const COVER = ['Mỹ Quyên', 'Kim Thu']
const STEPS = [
  { title: 'Giáo viên báo nghỉ', text: '“Em xin nghỉ thứ Năm vì đi khám bệnh.” Trợ lý soạn đơn.', cell: 'cell-pending', chip: 'bg-warn-bg text-warn-fg', icon: 'warn' },
  { title: 'Tổ trưởng chọn người', text: 'Hệ thống gợi ý đồng nghiệp trống tiết, kèm lý do.', cell: 'cell-proposed', chip: 'bg-proposed-bg text-proposed-fg', icon: 'spark' },
  { title: 'Ban Giám hiệu duyệt', text: 'Người dạy thay nhận báo và ghi chú bàn giao.', cell: 'cell-committed', chip: 'bg-ok-bg text-ok-fg', icon: 'check' },
]
const STEP_MS = 2400

function Lesson({ value, cover, step }: { value: string; cover?: string; step: number }) {
  if (!value) return <span className="min-h-[clamp(50px,7dvh,64px)]" />
  const [subject, room] = value.split(' ')
  const s = STEPS[step]
  return (
    <span className={`flex min-h-[clamp(50px,7dvh,64px)] flex-col justify-between rounded-[var(--radius-cell)] border border-cell-edge bg-white px-1.5 py-1 transition-colors duration-300 ${cover ? s.cell : ''}`}>
      <span className="flex items-center gap-1.5 text-sm font-semibold"><span className="size-2.5 shrink-0 rounded-full" style={{ background: subjectLook(subject).dot }} />{subject}<span className="font-medium text-ink-2">{room}</span></span>
      {cover && <span className={`flex items-center gap-1 rounded-md px-1 text-xs font-semibold ${s.chip}`}><Icon n={s.icon} size={12} className="max-xl:hidden" /><span className="truncate">{step === 0 ? 'Cần người' : cover}</span></span>}
    </span>
  )
}

export function LoginIntro() {
  const [step, setStep] = useState(() => (matchMedia('(prefers-reduced-motion: reduce)').matches ? STEPS.length - 1 : 0))
  const [auto, setAuto] = useState(true)
  useEffect(() => {
    if (!auto || step === STEPS.length - 1) return
    const t = setTimeout(() => setStep(step + 1), STEP_MS)
    return () => clearTimeout(t)
  }, [auto, step])
  return (
    <section aria-label="Giới thiệu" className="nav-bar hidden lg:block">
      <div className="mx-auto flex h-full min-h-dvh max-w-[920px] flex-col gap-4 px-[clamp(32px,4vw,64px)] py-[clamp(20px,3.5dvh,32px)]">
        <div className="flex items-center gap-2.5"><Logo /><p className="text-xl font-semibold">Trợ lý dạy thay</p></div>
        <div className="my-auto space-y-[clamp(16px,3dvh,32px)]">
          <h2 className="max-w-[16em] text-display font-semibold leading-[1.1] tracking-[-0.02em]">Báo nghỉ một câu, lớp vẫn có người dạy.</h2>
          <div className="rounded-[var(--radius-card)] bg-white p-3 text-ink" aria-hidden="true">
            <div className="grid grid-cols-5 gap-1">
              {DAYS.map((d, i) => <span key={d} className={`rounded-lg py-1.5 text-center text-sm font-semibold ${i === AWAY ? 'bg-btn-primary text-white' : 'bg-neutral-bg'}`}>{d}</span>)}
              {WEEK.flatMap((row, r) => row.map((v, c) => <Lesson key={`${r}-${c}`} value={v} cover={c === AWAY ? COVER[r] : undefined} step={step} />))}
            </div>
          </div>
          <ol className="grid grid-cols-3 gap-2">
            {STEPS.map((s, i) => (
              <li key={s.title}>
                <button type="button" aria-current={i === step ? 'step' : undefined} onClick={() => { setAuto(false); setStep(i) }} className={`nav-item flex h-full w-full flex-col px-3 py-2.5 text-left ${i === step ? 'border-white/30 bg-white/15 text-white' : ''}`}>
                  <span className="block text-base font-semibold">{i + 1}. {s.title}</span>
                  <span className="mt-0.5 block text-sm leading-snug">{s.text}</span>
                </button>
              </li>
            ))}
          </ol>
        </div>
        <p className="text-xs text-white/75">Tên người và thời khóa biểu trong hình là dữ liệu mẫu.</p>
      </div>
    </section>
  )
}
