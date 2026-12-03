import { useId, useState } from 'react'
import { useApi } from '../api/queries.ts'
import type { ActionInput } from '../api/types.ts'
import { Skeleton } from '../ui/kit'
import type { InputValue } from './fill'
import { messageOf } from './useWrite'

export const FIELD = 'w-full rounded-xl border border-input-edge bg-white px-3 text-[15px] font-normal text-ink disabled:bg-neutral-bg'
const fold = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase()

export function TeacherPicker({ value, onChange, roles, campusId, label, required }: { value: string; onChange: (id: string) => void; roles?: string[] | null; campusId?: string | null; label: string; required?: boolean }) {
  const q = useApi('/api/v1/users', { query: { limit: 200 } })
  const [text, setText] = useState('')
  const name = useId()
  const all = (q.data ?? []).filter((u) => (!roles?.length || u.roles.some((r) => roles.includes(r))) && (!campusId || u.campus_id === campusId))
  const shown = all.filter((u) => u.id === value || fold(`${u.name} ${u.department ?? ''}`).includes(fold(text)))
  return (
    <fieldset className="grid gap-1.5">
      <legend className="mb-1 text-[13px] font-semibold text-ink-2">{label}{required && ' (bắt buộc)'}</legend>
      <input type="search" aria-label="Tìm giáo viên theo tên hoặc tổ" placeholder="Tìm theo tên hoặc tổ" value={text} onChange={(e) => setText(e.target.value)} className={`${FIELD} min-h-11`} />
      {q.isPending ? <Skeleton className="h-32" /> : q.isError ? <p role="alert" className="text-[14px] text-danger">{messageOf(q.error)}</p> : (
        <div className="scroll-thin max-h-52 overflow-y-auto rounded-xl border border-line bg-white p-1">
          {shown.map((u) => (
            <label key={u.id} className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg px-2 text-[14px] text-ink hover:bg-neutral-bg">
              <input type="radio" name={name} checked={u.id === value} onChange={() => onChange(u.id)} className="size-4" />
              <span className="flex-1 font-medium">{u.name}</span><span className="text-[13px] text-ink-2">{u.department ?? ''}</span>
            </label>
          ))}
          {!shown.length && <p className="p-3 text-[14px] text-ink-2">Không có ai khớp.</p>}
        </div>
      )}
    </fieldset>
  )
}

export function InputField({ input, value, onChange, invalid }: { input: ActionInput; value: InputValue; onChange: (v: InputValue) => void; invalid?: boolean }) {
  const id = useId()
  const label = `${input.label}${input.required && input.kind !== 'period_selection' ? ' (bắt buộc)' : ''}`
  if (input.kind === 'teacher_picker') return <TeacherPicker label={input.label} required={input.required} value={value as string} onChange={onChange} roles={input.substitute_roles} campusId={input.campus_id} />
  if (input.kind === 'period_selection') {
    const picked = value as string[]
    return (
      <fieldset>
        <legend className="mb-1 text-[13px] font-semibold text-ink-2">{input.label}</legend>
        <div className="scroll-thin max-h-52 overflow-y-auto rounded-xl border border-line bg-white p-1">
          {(input.options ?? []).map((o) => (
            <label key={o.value} className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg px-2 text-[14px] font-medium text-ink hover:bg-neutral-bg">
              <input type="checkbox" checked={picked.includes(o.value)} onChange={(e) => onChange(e.target.checked ? [...picked, o.value] : picked.filter((x) => x !== o.value))} className="size-4" />{o.label}
            </label>
          ))}
        </div>
      </fieldset>
    )
  }
  const common = { id, required: input.required, 'aria-invalid': invalid || undefined, value: value as string }
  return (
    <label htmlFor={id} className="grid gap-1 text-[13px] font-semibold text-ink-2">{label}
      {input.kind === 'choice' ? (
        <select {...common} onChange={(e) => onChange(e.target.value)} className={`${FIELD} min-h-11`}>
          <option value="">Chọn…</option>
          {(input.options ?? []).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      ) : input.kind === 'date' ? (
        <input {...common} type="date" min={input.min ?? undefined} onChange={(e) => onChange(e.target.value)} className={`${FIELD} min-h-11`} />
      ) : (
        <textarea {...common} rows={input.name === 'text' || input.name === 'content' ? 5 : 2} onChange={(e) => onChange(e.target.value)} className={`${FIELD} py-2`} />
      )}
    </label>
  )
}
