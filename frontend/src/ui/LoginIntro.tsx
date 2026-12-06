import { useEffect, useState, type CSSProperties, type ReactNode } from 'react'
import { Icon } from './Icon'
import { Badge, Logo } from './kit'

const STEP_MS = 4500
const PANEL = 'rounded-[var(--radius-card)] bg-white shadow-[var(--card-shadow)]'

const enterAt = (ms: number) => ({ '--in': `${ms}ms` }) as CSSProperties

const Press = ({ children }: { children: ReactNode }) => (
  <span className="flex min-h-10 items-center justify-center gap-2 rounded-xl bg-btn-primary px-4 text-sm font-semibold text-white">{children}</span>
)

function AskScene() {
  return (
    <div className="flex h-full flex-col justify-center gap-4">
      <p className="scene-item ml-auto max-w-[80%] rounded-[20px] rounded-br-md bg-btn-primary px-5 py-3 text-xl font-medium leading-snug text-white" style={enterAt(300)}>Em xin nghỉ thứ Năm vì đi khám bệnh</p>
      <div className={`scene-item w-[82%] p-4 ${PANEL}`} style={enterAt(700)}>
        <p className="flex items-center gap-2 text-sm text-ink-2"><Icon n="spark" size={16} />Trợ lý đã soạn đơn</p>
        <div className="mt-2 flex items-center justify-between gap-2"><p className="text-xl font-semibold">Nghỉ ốm, thứ Năm 10/12</p><span className="shrink-0 whitespace-nowrap max-xl:hidden"><Badge tone="neutral" icon="edit">Bản nháp</Badge></span></div>
        <p className="mt-1 text-sm text-ink-2">Hai tiết cần người dạy thay: tiết 1 lớp 7C, tiết 2 lớp 6A</p>
        <div className="mt-3 flex"><Press><Icon n="send" size={16} />Gửi duyệt</Press></div>
      </div>
    </div>
  )
}

const PEOPLE = [
  { name: 'Lục Mỹ Quyên', why: ['Cùng môn', 'đã dạy lớp này', 'ít tiết dạy thay trong tháng'] },
  { name: 'Tạ Kim Thu', why: ['Cùng môn', 'ít tiết dạy thay trong tháng'] },
  { name: 'Từ Quốc Khôi', why: ['Cùng môn'] },
]

function PickScene() {
  return (
    <div className="flex h-full flex-col justify-center gap-2">
      <p className="scene-item mb-1 text-xl font-semibold" style={enterAt(280)}>Ai dạy thay lớp 7C, tiết 1 thứ Năm?</p>
      {PEOPLE.map((p, i) => (
        <div key={p.name} className={`scene-item flex items-center gap-3 px-4 ${PANEL} ${i ? 'py-2' : 'py-3.5 ring-2 ring-proposed'}`} style={enterAt(360 + i * 80)}>
          <span className={`grid size-8 shrink-0 place-items-center rounded-full text-sm font-semibold ${i ? 'bg-neutral-bg' : 'bg-proposed text-white'}`}>{i + 1}</span>
          <div className="min-w-0 flex-1">
            <p className={i ? 'text-sm font-semibold' : 'text-xl font-semibold'}>{p.name}</p>
            <p className="text-sm text-ink-2">{p.why.join(', ')}</p>
          </div>
          {i === 0 && <Badge tone="proposed" icon="spark">Gợi ý</Badge>}
        </div>
      ))}
    </div>
  )
}

function CoverScene() {
  return (
    <div className="flex h-full items-center justify-center gap-[clamp(16px,3vw,40px)]">
      <div className="min-w-0 flex-1 space-y-3">
        <p className="scene-item flex items-center gap-2 text-xl font-semibold" style={enterAt(280)}><span className="grid size-8 shrink-0 place-items-center rounded-full bg-committed text-white"><Icon n="check" size={18} /></span>Đơn đã duyệt</p>
        {[['Tiết 1, lớp 7C', 'Lục Mỹ Quyên'], ['Tiết 2, lớp 6A', 'Tạ Kim Thu']].map(([slot, who], i) => (
          <div key={slot} className="cell-committed scene-item rounded-[var(--radius-cell)] bg-white px-3 py-2" style={enterAt(360 + i * 80)}>
            <p className="text-sm text-ink-2">{slot}</p><p className="text-base font-semibold">{who}</p>
          </div>
        ))}
      </div>
      <div className="scene-item h-full w-[clamp(210px,42%,260px)] shrink-0 self-end overflow-hidden rounded-t-[32px] border-[6px] border-b-0 border-ink bg-neutral-bg p-3 pt-5" style={enterAt(700)}>
        <p className="flex items-center gap-1.5 text-sm font-semibold"><Icon n="bell" size={16} />Bạn được bố trí dạy thay</p>
        <div className={`mt-2 space-y-2 p-3 ${PANEL}`}>
          <p className="text-base font-semibold">Thứ Năm, tiết 1, lớp 7C</p>
          <div className="rounded-xl bg-neutral-bg p-2.5 text-sm leading-snug"><p className="font-semibold">Người nghỉ dặn</p><p className="text-ink-2">Luyện tập viết đoạn văn, chữa bài trong sách.</p></div>
          <Press>Xác nhận dạy</Press>
        </div>
      </div>
    </div>
  )
}

const STEPS = [
  { title: 'Giáo viên báo nghỉ', text: 'Nhắn một câu, Trợ lý soạn đơn và tìm các tiết cần người.', stage: 'bg-warn-bg pb-5', Scene: AskScene },
  { title: 'Tổ trưởng chọn người', text: 'Hệ thống xếp hạng đồng nghiệp trống tiết, nói rõ lý do.', stage: 'bg-proposed-bg pb-5', Scene: PickScene },
  { title: 'Lớp có người dạy', text: 'Ban Giám hiệu duyệt, người dạy thay nhận việc trên điện thoại.', stage: 'bg-ok-bg', Scene: CoverScene },
]

export function LoginIntro() {
  const [step, setStep] = useState(0)
  const [auto, setAuto] = useState(() => !matchMedia('(prefers-reduced-motion: reduce)').matches)
  useEffect(() => {
    if (!auto || step === STEPS.length - 1) return
    const t = setTimeout(() => setStep(step + 1), STEP_MS)
    return () => clearTimeout(t)
  }, [auto, step])
  return (
    <section aria-label="Giới thiệu" className="login-visual hidden lg:block">
      <div className="mx-auto flex h-full min-h-dvh max-w-[920px] flex-col gap-4 px-[clamp(32px,4vw,64px)] py-[clamp(20px,3.5dvh,32px)]">
        <div className="login-enter flex items-center gap-2.5"><Logo /><p className="text-xl font-semibold">Trợ lý dạy thay</p></div>
        <div className="my-auto space-y-[clamp(16px,3dvh,28px)]">
          <h2 className="login-enter max-w-[16em] text-display font-semibold leading-[1.1] tracking-[-0.02em]" style={{ animationDelay: '80ms' }}>Báo nghỉ một câu, lớp vẫn có người dạy.</h2>
          <div className="h-[clamp(310px,44dvh,400px)] overflow-hidden rounded-[var(--radius-frame)] text-ink" aria-hidden="true">
            <div className="scene-track" style={{ transform: `translateX(${step * -100}%)` }}>
              {STEPS.map(({ title, stage, Scene }, i) => <div key={title} data-now={i === step} className={`scene px-[clamp(20px,2.5vw,36px)] pt-5 ${stage}`}><Scene /></div>)}
            </div>
          </div>
          <ol className="grid grid-cols-3 gap-2">
            {STEPS.map((s, i) => (
              <li key={s.title}>
                <button type="button" aria-current={i === step ? 'step' : undefined} onClick={() => { setAuto(false); setStep(i) }} className={`nav-item flex h-full w-full flex-col px-3 py-2.5 text-left transition-colors duration-200 ease-[ease] ${i === step ? 'border-white/30 bg-white/15 text-white' : ''}`}>
                  <span className="block text-base font-semibold">{i + 1}. {s.title}</span>
                  <span className="mt-0.5 block text-sm leading-snug">{s.text}</span>
                </button>
              </li>
            ))}
          </ol>
        </div>
        <p className="login-enter text-xs text-white/75" style={{ animationDelay: '180ms' }}>Tên người và lịch dạy trong hình là dữ liệu mẫu.</p>
      </div>
    </section>
  )
}
