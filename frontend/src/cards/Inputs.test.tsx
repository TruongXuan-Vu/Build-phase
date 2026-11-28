import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { DirectoryUser } from '../types/api.ts'
import { InputField } from './Inputs.tsx'
import type { ActionInput } from './types.ts'

const person = (id: string, campus: string, roles: DirectoryUser['role'][] = ['teacher']): DirectoryUser => ({
  id,
  name: id,
  role: roles[0],
  roles,
  role_labels: [],
  department: 'Toán',
  campus_id: campus,
  campus_name: campus,
})

const loadDirectory = vi.fn((campus?: string | null) => {
  void campus
  return Promise.resolve([
    person('gv-a', 'campus-a'),
    person('gv-b', 'campus-b'),
    person('ht', 'campus-a', ['principal']),
    person('bgh-day', 'campus-a', ['bgh', 'teacher']), // vai trò phụ giáo viên
  ])
})
vi.mock('./directory.ts', () => ({ loadDirectory: (campus?: string | null) => loadDirectory(campus) }))

const picker = (campus_id: string | null, substitute_roles: string[] | null = ['teacher', 'dept_head']): ActionInput => ({
  name: 'teacher_id',
  kind: 'teacher_picker',
  label: 'Người dạy thay',
  required: true,
  default: null,
  options: null,
  min: null,
  campus_id,
  substitute_roles,
})

describe('TeacherPicker', () => {
  it('chỉ hiện người cùng cơ sở và có vai trò dạy thay (kể cả vai trò phụ)', async () => {
    render(<InputField input={picker('campus-a')} value="" onChange={() => {}} />)
    expect(await screen.findByRole('option', { name: /gv-a/ })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /bgh-day/ })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /gv-b/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /ht/ })).not.toBeInTheDocument() // không có vai trò dạy thay
    expect(loadDirectory).toHaveBeenLastCalledWith('campus-a') // server lọc theo cơ sở
  })

  it('lọc theo đúng danh sách vai trò thẻ gửi', async () => {
    render(<InputField input={picker(null, ['principal'])} value="" onChange={() => {}} />)
    expect(await screen.findByRole('option', { name: /ht/ })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /gv-a/ })).not.toBeInTheDocument()
  })

  it('không lọc theo cơ sở khi campus_id trống', async () => {
    render(<InputField input={picker(null)} value="" onChange={() => {}} />)
    expect(await screen.findByRole('option', { name: /gv-b/ })).toBeInTheDocument()
  })
})

describe('InputField choice', () => {
  const leaveType = (def: string | null): ActionInput => ({
    name: 'leave_type',
    kind: 'choice',
    label: 'Loại nghỉ',
    required: true,
    default: def,
    options: [
      { value: 'annual', label: 'Nghỉ phép năm' },
      { value: 'sick', label: 'Nghỉ ốm' },
    ],
    min: null,
  })

  it('hiện nhãn của server, chọn một giá trị và trả về mã (không in mã ra màn hình)', async () => {
    const onChange = vi.fn()
    render(<InputField input={leaveType('annual')} value="annual" onChange={onChange} />)
    const select = screen.getByLabelText(/Loại nghỉ/) as HTMLSelectElement
    expect([...select.options].map((o) => o.textContent)).toEqual(['Nghỉ phép năm', 'Nghỉ ốm'])
    await userEvent.setup().selectOptions(select, 'Nghỉ ốm')
    expect(onChange).toHaveBeenCalledWith('sick')
    expect(screen.queryByText('sick')).not.toBeInTheDocument()
  })

  it('chưa có giá trị thì có dòng "Chọn…" để ô bắt buộc không tự nhận loại đầu tiên', () => {
    render(<InputField input={leaveType(null)} value="" onChange={() => {}} />)
    const select = screen.getByLabelText(/Loại nghỉ/) as HTMLSelectElement
    expect(select.value).toBe('')
    expect(select.options[0].textContent).toBe('Chọn…')
  })
})
