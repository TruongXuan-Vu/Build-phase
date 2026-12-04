import { useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import { useApi } from '../api/queries.ts'
import type { Account } from '../api/types.ts'
import { fold } from '../cards/Inputs'
import { useWrite } from '../cards/useWrite'
import { fmtDate, vnClock } from '../data/dates'
import { useMe } from '../state/session'
import { Button, Dialog, EmptyState } from '../ui/kit'
import { Loaded } from '../ui/Query'

function lastLogin(a: Account) {
  if (!a.last_login_at) return 'Chưa đăng nhập'
  const c = vnClock(a.last_login_at)
  return `${fmtDate(c.iso)} ${c.hhmm}`
}

function ResetDialog({ account, onClose }: { account: Account; onClose: () => void }) {
  const { busy, write } = useWrite()
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [copied, setCopied] = useState('')
  const reset = async () => {
    const r = await write(() => api.post('/api/v1/users/{user_id}/reset-password', { path: { user_id: account.id } }), null)
    if (r.ok) setPassword(r.data.password)
    else setError(r.error)
  }
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(password)
      setCopied('Đã chép mật khẩu.')
    } catch {
      setCopied('Không chép được. Bạn chọn dòng mật khẩu rồi chép tay.')
    }
  }
  return createPortal(
    password ? (
      <Dialog key="done" title={`Mật khẩu mới của ${account.name}`} onClose={onClose} actions={<>
        <Button onClick={onClose}>Đóng</Button>
        <Button v="primary" data-action="copy_password" onClick={() => void copy()}>Chép mật khẩu</Button>
      </>}>
        <div className="space-y-3">
          <p>Mật khẩu chỉ hiện một lần này. Bạn chép lại trước khi đóng, rồi đưa tận tay.</p>
          <dl className="rounded-xl bg-neutral-bg p-3 text-ink">
            <dt className="text-sm font-semibold text-ink-2">Tên đăng nhập</dt><dd className="break-all">{account.email}</dd>
            <dt className="mt-2 text-sm font-semibold text-ink-2">Mật khẩu</dt><dd data-testid="new-password" className="select-all font-mono text-xl font-semibold">{password}</dd>
          </dl>
          <p className="text-sm">Người nhận tự đổi mật khẩu ở menu tài khoản góc trên.</p>
          <p role="status" className="text-sm font-semibold text-ink">{copied}</p>
        </div>
      </Dialog>
    ) : (
      <Dialog key="ask" title={`Cấp lại mật khẩu cho ${account.name}?`} onClose={onClose} actions={<>
        <Button onClick={onClose} disabled={busy}>Để sau</Button>
        <Button v="primary" data-action="reset_password" disabled={busy} onClick={() => void reset()}>{busy ? 'Đang cấp…' : 'Cấp lại mật khẩu'}</Button>
      </>}>
        <p>Mật khẩu cũ thôi dùng được ngay. Mọi máy đang mở tài khoản này phải đăng nhập lại.</p>
        {error && <p role="alert" className="mt-3 text-sm font-semibold text-danger">{error}</p>}
      </Dialog>
    ), document.body)
}

export function AccountsPage({ mobile }: { mobile?: boolean }) {
  const me = useMe()
  const q = useApi('/api/v1/accounts')
  const [text, setText] = useState('')
  const [target, setTarget] = useState<Account | null>(null)
  const action = (a: Account) => a.id === me.id
    ? <span className="text-sm text-ink-2">Tài khoản của bạn</span>
    : <Button aria-label={`Cấp lại mật khẩu cho ${a.name}`} className={mobile ? 'mt-2 w-full' : 'whitespace-nowrap'} onClick={() => setTarget(a)}>Cấp lại mật khẩu</Button>
  return (
    <section className="surface flex flex-col gap-3 p-4" aria-labelledby="ac-h">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="ac-h" className="mr-auto text-xl font-semibold">Người dùng trong trường</h2>
        <input type="search" aria-label="Tìm theo tên" value={text} onChange={(e) => setText(e.target.value)} placeholder="Tìm theo tên…" className={`min-h-11 rounded-xl border border-line bg-white px-3 text-sm text-ink ${mobile ? 'w-full' : 'w-72'}`} />
      </div>
      <Loaded q={q} label="danh sách tài khoản" height="h-96">{(all) => {
        const rows = all.filter((a) => fold(a.name).includes(fold(text.trim())))
        if (!rows.length) return <EmptyState icon="users" title="Không có ai tên như vậy" text="Bạn thử gõ ít chữ hơn." />
        return mobile ? (
          <ul className="space-y-2">{rows.map((a) => (
            <li key={a.id} data-account={a.id} className="rounded-xl bg-white p-3 ring-1 ring-line">
              <p className="font-semibold text-ink">{a.name}</p>
              <p className="text-sm text-ink-2">{[a.role_labels.join(', '), a.department].filter(Boolean).join(' · ')}</p>
              <p className="break-all text-sm text-ink">{a.email}</p>
              <p className="text-sm text-ink-2">{a.last_login_at ? `Đăng nhập gần nhất ${lastLogin(a)}` : lastLogin(a)}</p>
              {action(a)}
            </li>))}</ul>
        ) : (
          <div className="scroll-thin overflow-auto rounded-xl border border-line bg-white min-[1100px]:min-h-60 min-[1100px]:flex-[1_1_0]" tabIndex={0} role="region" aria-label="Bảng tài khoản">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Tài khoản của trường, xếp theo tên</caption>
              <thead className="sticky top-0 bg-neutral-bg text-ink-2"><tr>{['Họ tên', 'Vai trò', 'Tổ', 'Tên đăng nhập', 'Đăng nhập gần nhất'].map((x) => <th key={x} scope="col" className="px-3 py-2 font-semibold">{x}</th>)}<th scope="col" className="px-3 py-2"><span className="sr-only">Việc làm được</span></th></tr></thead>
              <tbody className="divide-y divide-divider">{rows.map((a) => (
                <tr key={a.id} data-account={a.id}><th scope="row" className="px-3 py-2 font-semibold text-ink">{a.name}</th><td className="px-3 py-2 text-ink">{a.role_labels.join(', ')}</td><td className="px-3 py-2 text-ink-2">{a.department}</td><td className="px-3 py-2 text-ink">{a.email}</td><td className="px-3 py-2 text-ink-2">{lastLogin(a)}</td><td className="px-3 py-1.5 text-right">{action(a)}</td></tr>))}</tbody>
            </table>
          </div>
        )
      }}</Loaded>
      {target && <ResetDialog account={target} onClose={() => setTarget(null)} />}
    </section>
  )
}
