import type { ReactNode } from 'react'
import CaseList from '../components/CaseList.tsx'

function RolePage({ title, hint, children }: { title: string; hint: string; children?: ReactNode }) {
  return (
    <section>
      <h1 className="text-2xl font-bold">{title}</h1>
      <p className="mt-1 text-sm text-slate-500">{hint}</p>
      <div className="mt-4">{children}</div>
    </section>
  )
}

// Trang giữ chỗ cho từng vai trò: chỉ để thấy guard hoạt động. Màn nghiệp vụ thật làm ở các PR sau.

export function MyCasesPage() {
  return (
    <RolePage title="Đơn của tôi" hint="Giữ chỗ: tạo đơn, sửa và gửi duyệt sẽ làm ở PR sau.">
      <CaseList />
    </RolePage>
  )
}

export function ApprovalsPage() {
  return (
    <RolePage title="Duyệt đơn" hint="Giữ chỗ: duyệt, từ chối, yêu cầu sửa sẽ làm ở PR sau. Tổ trưởng chỉ thấy đơn cùng tổ.">
      <CaseList />
    </RolePage>
  )
}

export function RegistrarPage() {
  return (
    <RolePage title="Giáo vụ" hint="Giữ chỗ: chốt người dạy thay sẽ làm ở PR sau.">
      <CaseList />
    </RolePage>
  )
}

export function AdminPage() {
  return <RolePage title="Quản trị" hint="Giữ chỗ: cấu hình pack sẽ làm ở PR sau." />
}
