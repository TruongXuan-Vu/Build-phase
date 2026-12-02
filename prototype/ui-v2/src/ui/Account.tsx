import { useEffect, useRef, useState } from 'react'
import { Icon } from './Icon'
import { Button } from './kit'
import { useStore } from '../state/store'
import { personOf, ROLE_LABEL } from '../data/scenario'
import { fx } from '../data/school'
import type { Role } from '../data/types'

/** Người có nhiều vai trò ở trường (bản thử: tổ trưởng cũng là giáo viên). Một vai trò thì không hỏi. */
const MULTI: Role[] = ['head', 'teacher']
const MULTI_EMAIL = 'to.truong@mayxanh.edu.vn'

/** Đăng nhập. Phiên giữ qua tải lại trang (cookie httpOnly ở backend), nên người dùng hiếm khi gặp màn này. */
export function LoginScreen() {
  const { d } = useStore()
  const [email, setEmail] = useState(MULTI_EMAIL)
  const [pw, setPw] = useState('')
  const [err, setErr] = useState('')
  const [pick, setPick] = useState(false)
  const [show, setShow] = useState(false)
  const enter = (r: Role) => { d({ t: 'role', role: r }); d({ t: 'patch', v: { authed: true } }) }
  const submit = () => {
    if (!email.includes('@') || !pw) { setErr('Bạn nhập email trường và mật khẩu.'); return }
    setErr('')
    if (email.trim() === MULTI_EMAIL) setPick(true)
    else enter('teacher')
  }
  return (
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,1.4fr)_minmax(460px,1fr)]">
      <Intro />
      <div className="flex flex-col p-4 sm:p-8">
      <section className="surface-solid rise m-auto w-full max-w-[460px] space-y-5 p-7 sm:p-9" aria-labelledby="lg-h" style={{ animationDelay: '120ms' }}>
        <div className="flex items-center gap-2.5 lg:hidden">
          <span className="grid size-10 place-items-center rounded-xl bg-btn-primary text-white"><Icon n="spark" size={20} /></span>
          <p className="leading-tight"><span className="block text-[17px] font-semibold">Trợ lý dạy thay</span><span className="text-[13px] text-ink-2">Trường Tiểu học và THCS Mây Xanh</span></p>
        </div>
        <p className="text-[14px] text-ink-2 lg:hidden">Báo nghỉ một câu, trợ lý tìm người dạy thay theo thời khóa biểu thật của trường.</p>
        {!pick ? (
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); submit() }}>
            <div className="space-y-1"><h1 id="lg-h" className="text-[28px] font-semibold leading-tight">Chào bạn</h1><p className="text-[15px] text-ink-2">Đăng nhập bằng tài khoản trường để tiếp tục.</p></div>
            <label className="grid gap-1 text-[13px] font-semibold text-ink-2">Email trường
              <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} className="min-h-12 rounded-xl border border-input-edge bg-white px-3 text-[15px] font-normal text-ink" />
            </label>
            <label className="grid gap-1 text-[13px] font-semibold text-ink-2">Mật khẩu
              <span className="relative">
                <input type={show ? 'text' : 'password'} autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} className="min-h-12 w-full rounded-xl border border-input-edge bg-white pl-3 pr-14 text-[15px] font-normal text-ink" />
                <button type="button" onClick={() => setShow((x) => !x)} aria-label={show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'} aria-pressed={show} className="absolute inset-y-0 right-0 grid w-12 place-items-center rounded-r-xl text-ink-2 hover:text-ink"><Icon n={show ? 'lock' : 'eye'} size={18} /></button>
              </span>
            </label>
            <label className="flex min-h-11 items-center gap-2 text-[14px] text-ink"><input type="checkbox" defaultChecked className="size-4" />Giữ đăng nhập trên máy này</label>
            {err && <p role="alert" className="text-[14px] font-semibold text-danger">{err}</p>}
            <Button type="submit" v="primary" big className="w-full">Đăng nhập</Button>
            <p className="border-t border-divider pt-4 text-[13px] text-ink-2">Quên mật khẩu thì báo văn phòng trường cấp lại. <span className="font-semibold">Bản thử:</span> nhập mật khẩu bất kỳ.</p>
          </form>
        ) : (
          <div className="space-y-3">
            <h1 id="lg-h" className="text-2xl font-semibold">Bạn vào với vai trò nào?</h1>
            <p className="text-[14px] text-ink-2">Tài khoản của bạn có 2 vai trò. Đổi lại được bất cứ lúc nào ở menu tài khoản góc trên.</p>
            <div className="grid gap-2">{MULTI.map((r) => (
              <button key={r} type="button" onClick={() => enter(r)} className="flex min-h-14 items-center gap-3 rounded-xl border border-line bg-white px-4 text-left font-semibold text-ink hover:border-ink">
                <Icon n={r === 'head' ? 'users' : 'user'} />{ROLE_LABEL[r]}<Icon n="right" className="ml-auto text-ink-2" />
              </button>))}</div>
          </div>
        )}
      </section>
      <p className="mt-6 text-center text-[12px] text-ink-2">Dữ liệu của trường chỉ người trong trường xem được · Mọi thay đổi được ghi vào Nhật ký</p>
      </div>
    </main>
  )
}


/** Ảnh chụp từ chính bản thử (dữ liệu đã ẩn danh), sinh bằng scripts/login-assets.mjs. */
const SLIDES = [
  { k: 'teacher', role: 'Giáo viên', icon: 'user', title: 'Nói một câu, trợ lý soạn đơn', text: 'Trợ lý đọc thời khóa biểu, tìm các tiết bị ảnh hưởng và trích quy chế. Bạn xem lại rồi gửi.' },
  { k: 'head', role: 'Tổ trưởng', icon: 'users', title: 'Chỉ xử lý việc gấp và ngoại lệ', text: 'Tiết hôm nay chưa có người hiện trên cùng, có đếm ngược tới giờ vào tiết.' },
  { k: 'vice', role: 'Ban Giám hiệu', icon: 'check', title: 'Duyệt ngay trên thời khóa biểu', text: 'Mỗi tiết có sẵn phương án và lý do. Duyệt cả gói, hoặc duyệt phần đã ổn.' },
  { k: 'admin', role: 'Quản trị', icon: 'upload', title: 'Sửa dữ liệu bằng lời', text: 'Đổi phân công qua trợ lý, xem trước trùng giờ và định mức rồi mới áp dụng.' },
] as const
const SLIDE_MS = 6000

/** Nửa trái màn đăng nhập (màn lớn): dự án làm gì, ảnh chụp thật của từng vai tự chuyển, số liệu trường đã nạp. */
function Intro() {
  const [i, setI] = useState(0)
  const [paused, setPaused] = useState(false)
  const still = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches || document.documentElement.dataset.instant === 'true'
  useEffect(() => {
    if (paused || still) return
    const t = setTimeout(() => setI((x) => (x + 1) % SLIDES.length), SLIDE_MS)
    return () => clearTimeout(t)
  }, [i, paused, still])
  const sl = SLIDES[i]
  return (
    <section aria-label="Giới thiệu" className="relative hidden overflow-hidden bg-[#141816] text-white lg:block">
      <span aria-hidden="true" className="login-glow pointer-events-none absolute -left-40 -top-40 size-[640px] rounded-full bg-[#2f6fed]/25 blur-3xl" />
      <span aria-hidden="true" className="login-glow pointer-events-none absolute -bottom-48 right-[-120px] size-[560px] rounded-full bg-[#10b981]/15 blur-3xl" style={{ animationDelay: '-9s' }} />
      <div className="relative mx-auto flex h-full min-h-dvh w-full max-w-[1000px] flex-col gap-6 px-[clamp(32px,4vw,72px)] py-8">
        <div className="rise flex items-center gap-2.5">
          <span className="relative inline-block h-7 w-9 shrink-0" aria-hidden="true"><span className="absolute left-0 top-0 size-6 rounded-full bg-brand" /><span className="absolute left-3 top-1 size-6 rounded-full bg-[#5b8cff] opacity-90" /></span>
          <p className="leading-tight"><span className="block text-[17px] font-semibold">Trợ lý dạy thay</span><span className="text-[13px] text-white/70">Trường Tiểu học và THCS Mây Xanh</span></p>
        </div>
        <div className="my-auto space-y-6">
          <div className="rise space-y-4" style={{ animationDelay: '80ms' }}>
            <h2 className="text-[clamp(36px,3.2vw,56px)] font-semibold leading-[1.06] tracking-[-0.02em]">Báo nghỉ một câu.<br /><span className="bg-gradient-to-r from-[#8fb3ff] to-[#7ee2b8] bg-clip-text text-transparent">Trợ lý lo phần còn lại.</span></h2>
            <p className="max-w-[640px] text-[clamp(15px,1.05vw,18px)] leading-relaxed text-white/75">Tìm người dạy thay, đổi tiết hay dạy bù cho từng tiết theo thời khóa biểu thật của trường, kèm căn cứ quy chế. Người có quyền chỉ cần xem và duyệt.</p>
            <ul className="[@media(max-height:820px)]:hidden flex flex-wrap gap-2 text-[13px] font-semibold" aria-label="Dữ liệu trường đã nạp">
              {[`${fx.classes.length} lớp`, `${fx.teachers.filter((t) => t.inTimetable).length} giáo viên`, `${fx.stats.lessons} tiết mỗi tuần`, 'Học kỳ I · từ 07/12/2026'].map((x) => <li key={x} className="rounded-full border border-white/15 bg-white/5 px-3 py-1 text-white/85">{x}</li>)}
            </ul>
          </div>
          {/* Ảnh chụp app trong khung trình duyệt, tự chuyển; dừng khi rê chuột hoặc focus */}
          <figure className="rise space-y-4" style={{ animationDelay: '160ms' }} onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
            <div className="overflow-hidden rounded-2xl border border-white/15 bg-[#0d100f] shadow-[0_30px_80px_-20px_rgba(0,0,0,0.7)]" style={{ maxWidth: 'max(320px, calc((100dvh - 640px) * 1.6))' }}>
              <div className="flex items-center gap-1.5 border-b border-white/10 px-3 py-2" aria-hidden="true">
                {['#ff5f57', '#febc2e', '#28c840'].map((c) => <span key={c} className="size-2.5 rounded-full" style={{ background: c }} />)}
                <span className="ml-3 rounded-md bg-white/10 px-3 py-0.5 text-[11px] text-white/60">trolydaythay · {sl.role}</span>
              </div>
              <div className="relative aspect-[16/10]">
                {SLIDES.map((x, n) => (
                  <img key={x.k} src={`${import.meta.env.BASE_URL}login/${x.k}.jpg`} alt={n === i ? `Ảnh chụp màn hình của vai ${x.role}: ${x.title}` : ''} aria-hidden={n !== i}
                    className={`absolute inset-0 size-full object-cover object-top transition-[opacity,transform] duration-700 ease-out ${n === i ? 'scale-100 opacity-100' : 'scale-[1.03] opacity-0'}`} />
                ))}
              </div>
            </div>
            <figcaption className="min-h-[52px]" aria-live="polite">
              <p className="text-[17px] font-semibold">{sl.title}</p>
              <p className="text-[14px] text-white/70">{sl.text}</p>
            </figcaption>
            <div role="tablist" aria-label="Xem theo vai" className="grid max-w-[760px] grid-cols-4 gap-2">
              {SLIDES.map((x, n) => (
                <button key={x.k} type="button" role="tab" aria-selected={n === i} onClick={() => setI(n)} className={`relative min-h-11 overflow-hidden rounded-xl border px-3 text-left text-[13px] font-semibold transition-colors ${n === i ? 'border-white/40 bg-white/10 text-white' : 'border-white/10 text-white/65 hover:text-white'}`}>
                  <span className="flex items-center gap-1.5"><Icon n={x.icon} size={15} />{x.role}</span>
                  {n === i && <span key={`${i}-${paused}`} aria-hidden="true" className="login-progress absolute inset-x-0 bottom-0 h-0.5 bg-white/80" style={{ animationDuration: `${SLIDE_MS}ms`, animationPlayState: paused || still ? 'paused' : 'running', transform: still ? 'scaleX(1)' : undefined }} />}
                </button>
              ))}
            </div>
          </figure>
        </div>
        <p className="[@media(max-height:820px)]:hidden text-[12px] text-white/55">Ảnh chụp từ bản thử. Tên người và tên trường là tên giả.</p>
      </div>
    </section>
  )
}

/** Menu tài khoản: tên, đổi vai trò (nếu có nhiều), đăng xuất. */
export function AccountMenu({ mobile = false }: { mobile?: boolean }) {
  const { s, d } = useStore()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const who = personOf(s.role)
  const initials = who.name.split(' ').slice(-2).map((w) => w[0]).join('')
  useEffect(() => {
    if (!open) return
    const f = (e: MouseEvent | KeyboardEvent) => { if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', f); document.addEventListener('keydown', f)
    return () => { document.removeEventListener('mousedown', f); document.removeEventListener('keydown', f) }
  }, [open])
  const multi = MULTI.includes(s.role)
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} aria-label={`Tài khoản: ${who.name}, ${who.title}`}
        className={mobile ? 'grid size-11 place-items-center rounded-full bg-white text-[13px] font-semibold text-ink ring-1 ring-line' : 'flex min-h-10 items-center gap-2 rounded-full border border-white/25 bg-white/10 p-0.5 text-white hover:bg-white/20 min-[1280px]:pr-3'}>
        {mobile ? <span aria-hidden="true">{initials}</span> : <>
          <span className="grid size-9 place-items-center rounded-full bg-white text-[13px] font-semibold text-ink" aria-hidden="true">{initials}</span>
          <span className="hidden text-left leading-tight min-[1280px]:block"><span className="block whitespace-nowrap text-[13px] font-semibold">{who.name}</span><span className="hidden max-w-[180px] truncate text-xs text-white/75 min-[1500px]:block">{who.title}</span></span>
          <Icon n="down" size={14} className="hidden min-[1280px]:block" />
        </>}
      </button>
      {open && (
        <div role="menu" aria-label="Tài khoản" className="surface-solid absolute right-0 z-50 mt-2 w-72 space-y-2 p-3 text-ink shadow-xl">
          <p className="px-1 leading-tight"><b className="block">{who.name}</b><span className="text-[13px] text-ink-2">{who.title}</span></p>
          {multi && (
            <div role="group" aria-label="Đổi vai trò" className="border-t border-divider pt-2">
              <p className="px-1 pb-1 text-xs font-bold uppercase tracking-wide text-ink-2">Vai trò</p>
              {MULTI.map((r) => (
                <button key={r} type="button" role="menuitemradio" aria-checked={s.role === r} onClick={() => { d({ t: 'role', role: r }); setOpen(false) }} className="flex min-h-11 w-full items-center gap-2 rounded-lg px-2 text-left text-[14px] font-semibold hover:bg-neutral-bg">
                  <span className="grid size-5 place-items-center rounded-full border-2 border-ink">{s.role === r && <span className="size-2.5 rounded-full bg-ink" />}</span>{ROLE_LABEL[r]}
                </button>))}
            </div>
          )}
          <button type="button" role="menuitem" onClick={() => { setOpen(false); d({ t: 'patch', v: { authed: false } }) }} className="flex min-h-11 w-full items-center gap-2 rounded-lg border-t border-divider px-2 text-left text-[14px] font-semibold hover:bg-neutral-bg">
            <Icon n="left" size={16} />Đăng xuất
          </button>
        </div>
      )}
    </div>
  )
}

/** Vào trang không thuộc vai trò hiện tại (ví dụ mở link người khác gửi): nói rõ trang dành cho ai, dẫn về trang của mình. */
export function Forbidden({ forWho, home }: { forWho: string; home: () => void }) {
  return (
    <section className="surface flex flex-col items-center justify-center gap-3 p-8 text-center" aria-labelledby="fb-h">
      <span className="grid size-14 place-items-center rounded-full bg-neutral-bg text-ink-2"><Icon n="lock" size={26} /></span>
      <h2 id="fb-h" className="text-xl font-semibold">Trang này không dành cho vai trò của bạn</h2>
      <p className="max-w-md text-ink-2">Trang này dành cho {forWho}. Nếu bạn cần xem, nhờ người có vai trò đó, hoặc đổi vai trò ở menu tài khoản nếu bạn có.</p>
      <Button v="primary" onClick={home}>Về Tổng quan</Button>
    </section>
  )
}
