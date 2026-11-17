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

// Trang giữ chỗ cho từng vai trò (Quy trình v2): chỉ để thấy guard hoạt động. Màn nghiệp vụ thật làm ở các PR sau.

export function MyCasesPage() {
  return (
    <RolePage title="Đơn của tôi" hint="Giữ chỗ (S1): tạo, sửa và gửi duyệt sẽ làm ở PR sau. Giáo viên, tổ trưởng, BGH gửi đơn như nhau.">
      <CaseList />
    </RolePage>
  )
}

export function DutiesPage() {
  return (
    <RolePage
      title="Việc dạy thay của tôi"
      hint="Giữ chỗ (S7): báo hoàn thành hoặc xin miễn kèm lý do sẽ làm ở PR sau. Người thay không được từ chối tùy ý."
    >
      <CaseList />
    </RolePage>
  )
}

export function ApprovalsPage() {
  return (
    <RolePage
      title="Duyệt đơn"
      hint="Giữ chỗ (S3): duyệt một bước, từ chối, yêu cầu sửa sẽ làm ở PR sau. Hiệu trưởng thấy mọi cơ sở; BGH chỉ thấy cơ sở được ủy quyền."
    >
      <CaseList state="awaiting_approval" />
    </RolePage>
  )
}

export function CoordinationPage() {
  return (
    <RolePage
      title="Điều phối dạy thay"
      hint="Giữ chỗ (S2): bố trí người thay, xử lý xin miễn, xếp dạy bù sẽ làm ở PR sau. Tổ trưởng chỉ thấy đơn cùng tổ."
    >
      <CaseList />
    </RolePage>
  )
}

export function DelegationsPage() {
  return (
    <RolePage
      title="Ủy quyền duyệt"
      hint="Giữ chỗ (S8): hiệu trưởng tạo, xem, thu hồi ủy quyền theo cơ sở sẽ làm ở PR sau; BGH chỉ xem ủy quyền của mình."
    />
  )
}

export function AdminPage() {
  return <RolePage title="Quản trị" hint="Giữ chỗ: cấu hình pack sẽ làm ở PR sau." />
}
