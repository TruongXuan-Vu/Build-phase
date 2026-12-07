import { useEffect, useRef, useState } from 'react'
import { messageOf } from '../cards/useWrite'
import { roleLabel, useMe, useSession } from '../state/session'
import { toggleTheme, useTheme } from '../state/theme'
import { Icon } from './Icon'
import { LoginIntro } from './LoginIntro'
import { Button, Logo } from './kit'
import { useNotify } from './Notice'
import { ChangePasswordDialog, PasswordField } from './Password'

export const initials = (name: string) => name.replace(/\(.*?\)/g, ' ').trim().split(/\s+/).slice(-2).map((w) => w[0]?.toUpperCase()).join('')

function SignInForm() {
  const { login } = useSession()
  const [email, setEmail] = useState('')
  const [pw, setPw] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    if (!email.trim() || !pw) { setErr('Bạn nhập email trường và mật khẩu.'); return }
    setErr('')
    setBusy(true)
    await login(email.trim(), pw).catch((e) => { setErr(messageOf(e)); setBusy(false) })
  }
  return (
    <form className="space-y-3" noValidate onSubmit={(e) => { e.preventDefault(); void submit() }}>
      <div className="space-y-1"><h1 id="lg-h" className="text-3xl font-semibold leading-tight">Chào bạn</h1><p className="text-base text-ink-2">Đăng nhập bằng tài khoản trường để tiếp tục.</p></div>
      <label className="grid gap-1 text-sm font-semibold text-ink-2">Email trường
        <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} className="min-h-12 rounded-xl border border-input-edge bg-white px-3 text-base font-normal text-ink" />
      </label>
      <PasswordField label="Mật khẩu" autoComplete="current-password" value={pw} onChange={setPw} />
      {err && <p role="alert" className="text-sm font-semibold text-danger">{err}</p>}
      <Button type="submit" v="primary" big disabled={busy} className="w-full">{busy ? 'Đang đăng nhập…' : 'Đăng nhập'}</Button>
      <p className="border-t border-divider pt-4 text-sm text-ink-2">Quên mật khẩu thì báo văn phòng trường cấp lại.</p>
    </form>
  )
}

function RolePicker() {
  const { choose } = useSession()
  const me = useMe()
  const [err, setErr] = useState('')
  return (
    <div className="space-y-3">
      <h1 id="lg-h" className="text-3xl font-semibold">Bạn vào với vai trò nào?</h1>
      <p className="text-sm text-ink-2">Tài khoản của bạn có {me.roles.length} vai trò. Đổi lại được bất cứ lúc nào ở menu tài khoản góc trên.</p>
      <div className="grid gap-2">{me.roles.map((r) => (
        <button key={r.role} type="button" onClick={() => void choose(r.role).catch((e) => setErr(messageOf(e)))} className="flex min-h-14 items-center gap-3 rounded-xl border border-line bg-white px-4 text-left font-semibold text-ink hover:border-ink">
          <Icon n="user" />{r.label}<Icon n="right" className="ml-auto text-ink-2" />
        </button>))}</div>
      {err && <p role="alert" className="text-sm font-semibold text-danger">{err}</p>}
    </div>
  )
}

export function ThemeToggle({ variant }: { variant: 'bar' | 'mobile' | 'surface' }) {
  const dark = useTheme() === 'dark'
  const label = dark ? 'Chuyển sang giao diện sáng' : 'Chuyển sang giao diện tối'
  const cls = variant === 'bar'
    ? 'grid size-10 place-items-center rounded-full border border-white/25 bg-white/10 text-white hover:bg-white/20'
    : variant === 'mobile'
      ? 'grid size-11 place-items-center rounded-full bg-white text-ink ring-1 ring-line'
      : 'inline-flex min-h-11 items-center gap-1.5 rounded-full border border-line bg-white px-3 text-xs font-semibold text-ink hover:bg-neutral-bg'
  return (
    <button type="button" onClick={toggleTheme} aria-label={label} title={label} className={cls}>
      <Icon n={dark ? 'sun' : 'moon'} size={18} />
      {variant === 'surface' && <span>{dark ? 'Giao diện sáng' : 'Giao diện tối'}</span>}
    </button>
  )
}

export function LoginScreen() {
  const { user } = useSession()
  return (
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,1.4fr)_minmax(460px,1fr)]">
      <LoginIntro />
      <div className="login-pane flex flex-col p-5 sm:p-8 lg:p-10">
        <div className="flex justify-end"><ThemeToggle variant="surface" /></div>
        <div className="m-auto w-full max-w-[460px]">
          <div className="login-side-logo login-enter hidden flex-col items-center gap-3 text-center lg:flex" style={{ animationDelay: '160ms' }}>
            <Logo />
            <p>Trợ lý dạy thay</p>
          </div>
          <section className="login-card surface-solid w-full space-y-5 p-7 sm:p-9" aria-labelledby="lg-h">
            <div className="flex items-center gap-3 lg:hidden">
              <Logo />
              <p className="text-2xl font-semibold">Trợ lý dạy thay</p>
            </div>
            <p className="text-sm text-ink-2 lg:hidden">Báo nghỉ một câu, trợ lý soạn đơn và gợi ý người dạy thay theo thời khóa biểu của trường.</p>
            {user && user.roles.length > 1 ? <RolePicker /> : <SignInForm />}
          </section>
        </div>
        <p className="login-enter mt-6 text-center text-xs text-ink-2" style={{ animationDelay: '220ms' }}>Dữ liệu của trường chỉ người trong trường xem được · Mọi thay đổi được ghi vào Nhật ký</p>
      </div>
    </main>
  )
}

const ITEM = 'flex min-h-11 w-full items-center gap-2 rounded-lg px-2 text-left text-sm font-semibold hover:bg-neutral-bg'

export function AccountMenu({ mobile = false }: { mobile?: boolean }) {
  const me = useMe()
  const { choose, logout } = useSession()
  const notify = useNotify()
  const [open, setOpen] = useState(false)
  const [changing, setChanging] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const title = roleLabel(me)
  const letters = initials(me.name)
  useEffect(() => {
    if (!open) return
    const f = (e: MouseEvent | KeyboardEvent) => { if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', f); document.addEventListener('keydown', f)
    return () => { document.removeEventListener('mousedown', f); document.removeEventListener('keydown', f) }
  }, [open])
  return (
    <div ref={ref} className="relative">
      <button ref={trigger} type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} aria-label={`Tài khoản: ${me.name}, ${title}`}
        className={mobile ? 'grid size-11 place-items-center rounded-full bg-white text-sm font-semibold text-ink ring-1 ring-line' : 'flex min-h-10 items-center gap-2 rounded-full border border-white/25 bg-white/10 p-0.5 text-white hover:bg-white/20 min-[1280px]:pr-3'}>
        {mobile ? <span aria-hidden="true">{letters}</span> : <>
          <span className="grid size-9 place-items-center rounded-full bg-white text-sm font-semibold text-ink" aria-hidden="true">{letters}</span>
          <span className="hidden text-left leading-tight min-[1280px]:block"><span className="block whitespace-nowrap text-sm font-semibold">{me.name}</span><span className="hidden max-w-[180px] truncate text-xs text-white/75 min-[1500px]:block">{title}</span></span>
          <Icon n="down" size={14} className="hidden min-[1280px]:block" />
        </>}
      </button>
      {open && (
        <div role="menu" aria-label="Tài khoản" className="surface-solid absolute right-0 z-50 mt-2 w-72 space-y-2 p-3 text-ink shadow-xl">
          <p className="px-1 leading-tight"><b className="block">{me.name}</b><span className="text-sm text-ink-2">{title}</span></p>
          {me.roles.length > 1 && (
            <div role="group" aria-label="Đổi vai trò" className="border-t border-divider pt-2">
              <p className="px-1 pb-1 text-xs font-bold text-ink-2">Vai trò</p>
              {me.roles.map((r) => (
                <button key={r.role} type="button" role="menuitemradio" aria-checked={me.role === r.role} onClick={() => void choose(r.role).catch((e) => notify('bad', messageOf(e)))} className={ITEM}>
                  <span className="grid size-5 place-items-center rounded-full border-2 border-ink">{me.role === r.role && <span className="size-2.5 rounded-full bg-ink" />}</span>{r.label}
                </button>))}
            </div>
          )}
          <div className="border-t border-divider pt-2">
            <button type="button" role="menuitem" onClick={() => { trigger.current?.focus(); setOpen(false); setChanging(true) }} className={ITEM}><Icon n="lock" size={16} />Đổi mật khẩu</button>
            <button type="button" role="menuitem" onClick={() => void logout()} className={ITEM}><Icon n="left" size={16} />Đăng xuất</button>
          </div>
        </div>
      )}
      {changing && <ChangePasswordDialog onClose={() => setChanging(false)} />}
    </div>
  )
}

export function Forbidden({ forWho, home }: { forWho: string; home: () => void }) {
  return (
    <section className="surface flex flex-col items-center justify-center gap-3 p-8 text-center" aria-labelledby="fb-h">
      <span className="grid size-14 place-items-center rounded-full bg-neutral-bg text-ink-2"><Icon n="lock" size={26} /></span>
      <h2 id="fb-h" className="text-xl font-semibold">Trang này không dành cho vai trò của bạn</h2>
      <p className="max-w-md text-ink-2">Trang này dành cho {forWho}. Nếu bạn cần xem, nhờ người có vai trò đó, hoặc đổi vai trò ở menu tài khoản nếu bạn có.</p>
      <Button v="primary" onClick={home}>Về trang đầu</Button>
    </section>
  )
}
