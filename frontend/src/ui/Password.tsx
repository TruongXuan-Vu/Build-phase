import { useId, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import { messageOf } from '../cards/useWrite'
import { passwordProblem } from '../data/password'
import { useMe } from '../state/session'
import { Icon } from './Icon'
import { Button, Dialog } from './kit'
import { useNotify } from './Notice'

export function PasswordField({ label, value, onChange, autoComplete }: { label: string; value: string; onChange: (v: string) => void; autoComplete: 'current-password' | 'new-password' }) {
  const id = useId()
  const [show, setShow] = useState(false)
  return (
    <div className="grid gap-1 text-sm font-semibold text-ink-2"><label htmlFor={id}>{label}</label>
      <span className="relative">
        <input id={id} type={show ? 'text' : 'password'} autoComplete={autoComplete} value={value} onChange={(e) => onChange(e.target.value)} className="min-h-12 w-full rounded-xl border border-input-edge bg-white pl-3 pr-14 text-base font-normal text-ink" />
        <button type="button" onClick={() => setShow((x) => !x)} aria-label={`${show ? 'Ẩn' : 'Hiện'} ${label.toLowerCase()}`} aria-pressed={show} className="absolute inset-y-0 right-0 grid w-12 place-items-center rounded-r-xl text-ink-2 hover:text-ink"><Icon n={show ? 'lock' : 'eye'} size={18} /></button>
      </span>
    </div>
  )
}

export function ChangePasswordDialog({ onClose }: { onClose: () => void }) {
  const me = useMe()
  const notify = useNotify()
  const form = useId()
  const [v, setV] = useState({ current: '', next: '', again: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    const problem = passwordProblem(v)
    setError(problem)
    if (problem) return
    setBusy(true)
    try {
      await api.changePassword(v.current, v.next)
      notify('ok', 'Đã đổi mật khẩu. Máy khác đang mở tài khoản này phải đăng nhập lại.')
      onClose()
    } catch (e) {
      setError(messageOf(e))
      setBusy(false)
    }
  }
  return createPortal(
    <Dialog title="Đổi mật khẩu" onClose={onClose} actions={<>
      <Button onClick={onClose} disabled={busy}>Để sau</Button>
      <Button v="primary" type="submit" form={form} data-action="change_password" disabled={busy}>{busy ? 'Đang đổi…' : 'Đổi mật khẩu'}</Button>
    </>}>
      <form id={form} className="space-y-3" noValidate onSubmit={(e) => { e.preventDefault(); void submit() }}>
        <input type="text" autoComplete="username" value={me.email} readOnly hidden />
        <PasswordField label="Mật khẩu hiện tại" autoComplete="current-password" value={v.current} onChange={(current) => setV({ ...v, current })} />
        <PasswordField label="Mật khẩu mới" autoComplete="new-password" value={v.next} onChange={(next) => setV({ ...v, next })} />
        <PasswordField label="Nhập lại mật khẩu mới" autoComplete="new-password" value={v.again} onChange={(again) => setV({ ...v, again })} />
        <p className="text-sm">Ít nhất 10 ký tự. Đổi xong, máy khác đang mở tài khoản này phải đăng nhập lại.</p>
        {error && <p role="alert" className="text-sm font-semibold text-danger">{error}</p>}
      </form>
    </Dialog>, document.body)
}
