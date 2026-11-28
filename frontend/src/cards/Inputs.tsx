import { useEffect, useMemo, useState } from 'react'
import type { DirectoryUser } from '../types/api.ts'
import { loadDirectory } from './directory.ts'
import type { InputValue } from './fill.ts'
import { FIELD } from './styles.ts'
import type { ActionInput } from './types.ts'


function TeacherPicker({ input, value, onChange }: { input: ActionInput; value: string; onChange: (v: string) => void }) {
  const [people, setPeople] = useState<DirectoryUser[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [q, setQ] = useState('')
  const rolesKey = input.substitute_roles?.join(',') ?? null // khóa chuỗi: mảng mới cùng nội dung không nạp lại
  useEffect(() => {
    let live = true
    const roles = rolesKey === null ? null : rolesKey.split(',')
    loadDirectory(input.campus_id)
      .then(
        (rows) =>
          live &&
          setPeople(
            rows.filter(
              (u) =>
                (!roles || u.roles.some((r) => roles.includes(r))) &&
                (!input.campus_id || u.campus_id === input.campus_id),
            ),
          ),
      )
      .catch(() => live && setFailed(true))
    return () => {
      live = false
    }
  }, [input.campus_id, rolesKey])
  const shown = useMemo(() => {
    const key = q.trim().toLocaleLowerCase('vi')
    const rows = people ?? []
    return key ? rows.filter((u) => u.name.toLocaleLowerCase('vi').includes(key) || u.id === value) : rows
  }, [people, q, value])
  const id = `in-${input.name}`
  if (failed)
    return (
      <label className="block text-sm">
        <span className="mb-1 block font-medium">{input.label}</span>
        <input id={id} className={FIELD} value={value} onChange={(e) => onChange(e.target.value)} placeholder="Mã giáo viên" />
        <span className="mt-1 block text-xs text-muted-foreground">Không tải được danh bạ; nhập mã giáo viên.</span>
      </label>
    )
  return (
    <div className="text-sm">
      <label htmlFor={id} className="mb-1 block font-medium">
        {input.label}
      </label>
      <input
        aria-label={`Tìm ${input.label.toLocaleLowerCase('vi')}`}
        className={`${FIELD} mb-1`}
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Gõ tên để lọc…"
      />
      <select id={id} className={FIELD} value={value} onChange={(e) => onChange(e.target.value)} disabled={people === null}>
        <option value="">{people === null ? 'Đang tải danh bạ…' : 'Chọn giáo viên'}</option>
        {shown.map((u) => (
          <option key={u.id} value={u.id}>
            {u.name}
            {u.department ? ` · Tổ ${u.department}` : ''}
            {u.campus_name ? ` · ${u.campus_name}` : ''}
          </option>
        ))}
      </select>
    </div>
  )
}

export function InputField({
  input,
  value,
  onChange,
}: {
  input: ActionInput
  value: InputValue
  onChange: (v: InputValue) => void
}) {
  const id = `in-${input.name}`
  const label = (
    <label htmlFor={id} className="mb-1 block font-medium">
      {input.label}
      <span className="font-normal text-muted-foreground">{input.required ? ' (bắt buộc)' : ' (không bắt buộc)'}</span>
    </label>
  )
  switch (input.kind) {
    case 'note':
      return (
        <div className="text-sm">
          {label}
          <textarea id={id} rows={3} aria-required={input.required} className={FIELD} value={String(value)} onChange={(e) => onChange(e.target.value)} />
        </div>
      )
    case 'date':
      return (
        <div className="text-sm">
          {label}
          <input
            id={id}
            type="date"
           
            aria-required={input.required}
            className={FIELD}
            value={String(value)}
            min={input.min ?? undefined}
            onChange={(e) => onChange(e.target.value)}
          />
        </div>
      )
    case 'choice':
      return (
        <div className="text-sm">
          {label}
          <select id={id} aria-required={input.required} className={FIELD} value={String(value)} onChange={(e) => onChange(e.target.value)}>
            {String(value) === '' && <option value="">Chọn…</option>}
            {(input.options ?? []).map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
      )
    case 'teacher_picker':
      return <TeacherPicker input={input} value={String(value)} onChange={onChange} />
    case 'period_selection': {
      const picked = Array.isArray(value) ? value : []
      return (
        <fieldset className="m-0 border-0 p-0 text-sm">
          <legend className="mb-1 font-medium">
            {input.label}
            <span className="font-normal text-muted-foreground">{input.required ? ' (bắt buộc)' : ' (không bắt buộc)'}</span>
          </legend>
          <div className="flex flex-col gap-1">
            {(input.options ?? []).map((o) => (
              <label key={o.value} className="flex min-h-11 items-center gap-3 md:min-h-8">
                <input
                  type="checkbox"
                  className="h-5 w-5 flex-none accent-primary"
                  checked={picked.includes(o.value)}
                  onChange={(e) =>
                    onChange(e.target.checked ? [...picked, o.value] : picked.filter((x) => x !== o.value))
                  }
                />
                {o.label}
              </label>
            ))}
          </div>
        </fieldset>
      )
    }
    default:
      return (
        <div className="text-sm">
          {label}
          <input id={id} aria-required={input.required} className={FIELD} value={String(value)} onChange={(e) => onChange(e.target.value)} />
        </div>
      )
  }
}
