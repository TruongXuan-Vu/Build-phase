import { useState } from 'react'
import { useStore, defaultView, type UiState } from '../state/store'
import { ROLE_LABEL } from '../data/scenario'
import type { Role } from '../data/types'
import { Icon } from './Icon'
import { useActions } from '../state/actions'

/** Điều khiển chỉ dành cho người làm thử (không thuộc sản phẩm). */
export function DevPanel({ floating = false, compact = false }: { floating?: boolean; compact?: boolean }) {
  const { s, d } = useStore()
  const act = useActions()
  const [open, setOpen] = useState(false)
  if (new URLSearchParams(location.search).get('dev') === '0') return null
  const roles = Object.keys(ROLE_LABEL) as Role[]
  const states: [UiState, string][] = [['normal', 'Bình thường'], ['loading', 'Đang tải'], ['empty', 'Trống'], ['agentError', 'Trợ lý lỗi'], ['conflict', 'Người khác đã xử lý']]
  return (
    <div className={floating ? 'fixed bottom-3 left-3 z-40' : 'relative'}>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-haspopup="true" aria-label={compact ? `Điều khiển thử, vai trò: ${ROLE_LABEL[s.role]}` : undefined} title={compact ? ROLE_LABEL[s.role] : undefined} className="flex min-h-11 items-center gap-1.5 rounded-xl border border-white bg-white px-3 md:min-h-10 text-xs font-bold text-ink">
        <span className="rounded bg-ink px-1 text-[10px] text-white">DEV</span>{!compact && ROLE_LABEL[s.role]}<Icon n="down" size={14} />
      </button>
      {open && (
        <div role="group" aria-label="Điều khiển thử" className={`surface-solid absolute z-50 w-72 ${floating ? 'bottom-full left-0 mb-2' : 'right-0 mt-2'} space-y-3 p-3 text-[13px] text-ink shadow-xl`}>
          <fieldset><legend className="mb-1 font-bold">Vai trò</legend>
            <div className="grid gap-1">{roles.map((r) => (
              <label key={r} className="flex min-h-9 items-center gap-2"><input type="radio" name="role" checked={s.role === r} onChange={() => d({ t: 'role', role: r })} />{ROLE_LABEL[r]}</label>))}</div></fieldset>
          <fieldset><legend className="mb-1 font-bold">Trạng thái màn hình</legend>
            <div className="grid grid-cols-2 gap-1">{states.map(([k, l]) => (
              <label key={k} className="flex min-h-9 items-center gap-2"><input type="radio" name="ui" checked={s.ui === k} onChange={() => d({ t: 'patch', v: { ui: k } })} />{l}</label>))}</div></fieldset>
          <fieldset><legend className="mb-1 font-bold">Xem phương án</legend>
            <div className="flex gap-3">{([['cover', 'Cover flow 3D'], ['flat', 'Phẳng']] as const).map(([k, l]) => (
              <label key={k} className="flex min-h-9 items-center gap-2"><input type="radio" name="pm" checked={s.plans === k} onChange={() => d({ t: 'patch', v: { plans: k } })} />{l}</label>))}</div></fieldset>
          <button type="button" className="min-h-9 w-full rounded-lg border border-line font-semibold" onClick={() => { act.reset(); d({ t: 'role', role: s.role }); d({ t: 'patch', v: { view: defaultView(s.role), ui: 'normal' } }); setOpen(false) }}>Làm lại kịch bản</button>
        </div>
      )}
    </div>
  )
}
