import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useAuth } from '../auth/useAuth.ts'
import { BTN, FIELD as FIELD_BASE } from '../cards/styles.ts'
import { fullDate } from '../cards/format.ts'
import { SidebarThreads } from '../components/ThreadList.tsx'
import { ApiError, api } from '../lib/api.ts'
import type { Campus, Delegation, DirectoryUser } from '../types/api.ts'

const FIELD = `${FIELD_BASE} mt-1 text-foreground`

/** Hôm nay theo giờ Việt Nam, dạng YYYY-MM-DD (cùng dạng với valid_from/valid_to để so sánh chuỗi). */
function todayVN(): string {
  return new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Ho_Chi_Minh' })
}

function status(d: Delegation, today: string): { label: string; dot: string } {
  if (d.revoked_at) return { label: 'Đã thu hồi', dot: 'bg-muted-foreground' }
  if (d.active) return { label: 'Đang hiệu lực', dot: 'bg-success' }
  if (today < d.valid_from) return { label: 'Chưa bắt đầu', dot: 'bg-waiting' }
  return { label: 'Đã hết hạn', dot: 'bg-muted-foreground' }
}

/**
 * Ủy quyền duyệt (T-040, S8; dựa trên trang của #23). Hiệu trưởng tạo ủy quyền mới cho một thành viên BGH theo cơ sở và
 * khoảng ngày, thu hồi khi cần; BGH chỉ xem ủy quyền của mình. Gia hạn và thu hồi cũng có trên thẻ `delegation_draft` ở
 * mục Trợ lý khi sắp hết hạn. Danh sách ủy quyền hiện có đứng trước (việc cần theo dõi), biểu mẫu tạo mới đứng sau.
 */
export default function DelegationsPage() {
  const { user } = useAuth()
  const canManage = user?.role === 'principal'
  const [rows, setRows] = useState<Delegation[] | null>(null)
  const [people, setPeople] = useState<DirectoryUser[]>([])
  const [campuses, setCampuses] = useState<Campus[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirmId, setConfirmId] = useState<string | null>(null)
  const [form, setForm] = useState({ delegate_id: '', campus_id: '', valid_from: '', valid_to: '' })
  const confirmRef = useRef<HTMLDivElement>(null)
  const revokeBtn = useRef<Record<string, HTMLButtonElement | null>>({})
  const today = todayVN()

  const refresh = useCallback(async () => {
    try {
      setRows(await api.listDelegations())
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Không tải được danh sách ủy quyền')
      setRows([])
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- nạp dữ liệu khi mở trang
    void refresh()
    api.campuses().then(setCampuses).catch(() => setCampuses([]))
    api
      .users({ role: 'bgh', limit: 200 })
      .then(setPeople)
      .catch(() => setPeople([]))
  }, [refresh])

  // Hộp xác nhận thu hồi nhận focus khi mở (bàn phím và trình đọc màn hình); Esc hoặc "Quay lại" trả focus về nút Thu hồi.
  useEffect(() => {
    if (confirmId) confirmRef.current?.focus()
  }, [confirmId])

  function closeConfirm() {
    const id = confirmId
    setConfirmId(null)
    if (id) requestAnimationFrame(() => revokeBtn.current[id]?.focus())
  }

  function onConfirmKey(e: KeyboardEvent) {
    if (e.key === 'Escape') closeConfirm()
  }

  const nameOf = (id: string) => people.find((p) => p.id === id)?.name ?? (id === user?.id ? user.name : id)
  const campusOf = (id: string) => campuses.find((c) => c.id === id)?.name ?? id

  async function create(e: FormEvent) {
    e.preventDefault()
    if (form.valid_to < form.valid_from) {
      setError('Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await api.createDelegation(form)
      setForm({ delegate_id: '', campus_id: '', valid_from: '', valid_to: '' })
      await refresh()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Không tạo được ủy quyền')
    } finally {
      setBusy(false)
    }
  }

  async function revoke(id: string) {
    setBusy(true)
    setError(null)
    try {
      await api.revokeDelegation(id)
      setConfirmId(null)
      await refresh()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Không thu hồi được ủy quyền')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
    <SidebarThreads />
    <section className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6">
      <h1 className="m-0 text-xl font-semibold leading-7">Ủy quyền duyệt</h1>
      <p className="m-0 text-sm text-muted-foreground">
        {canManage
          ? 'Cho thành viên BGH duyệt đơn và điều phối dạy thay của một cơ sở trong khoảng ngày. Hết ngày tự hết hiệu lực.'
          : 'Các ủy quyền bạn được nhận. Chỉ hiệu trưởng tạo, gia hạn hoặc thu hồi.'}
      </p>
      {error && (
        <p role="alert" className="mt-3 rounded-md border border-destructive/40 bg-destructive/5 p-2 text-destructive-text">
          {error}
        </p>
      )}

      {rows === null && (
        <p role="status" className="mt-4 text-muted-foreground">
          Đang tải ủy quyền…
        </p>
      )}
      {rows?.length === 0 && !error && (
        <p className="mt-4 text-muted-foreground">
          {canManage ? 'Chưa có ủy quyền nào. Tạo ủy quyền đầu tiên ở biểu mẫu bên dưới.' : 'Bạn chưa được ủy quyền duyệt cơ sở nào.'}
        </p>
      )}
      <ul className="m-0 mt-4 flex list-none flex-col gap-2 p-0">
        {rows?.map((d) => {
          const st = status(d, today)
          return (
            <li key={d.id} className="rounded-lg border border-border bg-card px-4 py-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="m-0 font-medium">
                    {nameOf(d.delegate_id)} · {campusOf(d.campus_id)}
                  </p>
                  <p className="m-0 text-sm text-muted-foreground">
                    {fullDate(d.valid_from)} – {fullDate(d.valid_to)}
                  </p>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-border px-2 text-xs leading-5">
                  <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${st.dot}`} />
                  {st.label}
                </span>
              </div>
              {canManage && !d.revoked_at && (
                <div className="mt-2">
                  {confirmId === d.id ? (
                    <div
                      ref={confirmRef}
                      role="alertdialog"
                      aria-labelledby={`rv-t-${d.id}`}
                      aria-describedby={`rv-b-${d.id}`}
                      tabIndex={-1}
                      onKeyDown={onConfirmKey}
                      className="rounded-md border border-foreground p-3 outline-none"
                    >
                      <p id={`rv-t-${d.id}`} className="m-0 font-semibold">
                        Thu hồi ủy quyền này?
                      </p>
                      <p id={`rv-b-${d.id}`} className="m-0 text-muted-foreground">
                        Người được ủy quyền không duyệt được đơn của cơ sở này nữa. Không hoàn tác được; muốn cấp lại thì tạo
                        ủy quyền mới.
                      </p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        <button type="button" className={BTN.danger} disabled={busy} onClick={() => void revoke(d.id)}>
                          {busy ? 'Đang lưu…' : 'Thu hồi'}
                        </button>
                        <button type="button" className={BTN.secondary} onClick={closeConfirm}>
                          Quay lại
                        </button>
                      </div>
                    </div>
                  ) : (
                    <button
                      type="button"
                      ref={(el) => {
                        revokeBtn.current[d.id] = el
                      }}
                      className={BTN.secondary}
                      onClick={() => setConfirmId(d.id)}
                    >
                      Thu hồi
                    </button>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>

      {canManage && (
        <form onSubmit={create} aria-labelledby="dl-new" className="mt-6 grid gap-3 rounded-lg border border-border bg-card p-4 sm:grid-cols-2">
          <h2 id="dl-new" className="m-0 text-[15px] font-semibold sm:col-span-2">
            Cấp ủy quyền mới
          </h2>
          <label className="text-sm font-medium">
            Người được ủy quyền
            <select
              required
              className={FIELD}
              value={form.delegate_id}
              onChange={(e) => setForm({ ...form, delegate_id: e.target.value })}
            >
              <option value="">Chọn thành viên BGH</option>
              {people.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.campus_name ? ` · ${p.campus_name}` : ''}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm font-medium">
            Cơ sở
            <select required className={FIELD} value={form.campus_id} onChange={(e) => setForm({ ...form, campus_id: e.target.value })}>
              <option value="">Chọn cơ sở</option>
              {campuses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm font-medium">
            Từ ngày
            <input required type="date" className={FIELD} value={form.valid_from} onChange={(e) => setForm({ ...form, valid_from: e.target.value })} />
          </label>
          <label className="text-sm font-medium">
            Đến ngày
            <input
              required
              type="date"
              min={form.valid_from || undefined}
              className={FIELD}
              value={form.valid_to}
              onChange={(e) => setForm({ ...form, valid_to: e.target.value })}
            />
          </label>
          <div className="sm:col-span-2">
            <button type="submit" className={BTN.primary} disabled={busy}>
              {busy ? 'Đang lưu…' : 'Tạo ủy quyền'}
            </button>
          </div>
        </form>
      )}
    </section>
    </>
  )
}
