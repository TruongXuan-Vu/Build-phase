import { lazy, Suspense, type ReactElement } from 'react'
import { Route, Routes } from 'react-router'
import { PAGES } from './auth/access.ts'
import RequireRole from './auth/RequireRole.tsx'
import Layout from './components/Layout.tsx'
import AssistantPage from './pages/AssistantPage.tsx'
import LoginPage from './pages/LoginPage.tsx'
import NotFoundPage from './pages/NotFoundPage.tsx'
import RolePickerPage from './pages/RolePickerPage.tsx'

// Hai trang chỉ cho hiệu trưởng/BGH/quản trị: tách mã ra, giáo viên không phải tải.
const AuditPage = lazy(() => import('./pages/AuditPage.tsx'))
const DelegationsPage = lazy(() => import('./pages/DelegationsPage.tsx'))

function Loading() {
  return (
    <p role="status" className="m-0 px-6 py-6 text-muted-foreground">
      Đang tải…
    </p>
  )
}

// Trang nào ai được vào khai báo ở auth/access.ts (PAGES); ở đây chỉ nối `key` với màn hình.
const ELEMENTS: Record<string, ReactElement> = {
  assistant: <AssistantPage />,
  audit: (
    <Suspense fallback={<Loading />}>
      <AuditPage />
    </Suspense>
  ),
  delegations: (
    <Suspense fallback={<Loading />}>
      <DelegationsPage />
    </Suspense>
  ),
  'choose-role': <RolePickerPage />,
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/login" element={<LoginPage />} />
        {PAGES.map((p) => (
          <Route key={p.key} path={p.path} element={<RequireRole roles={p.roles}>{ELEMENTS[p.key]}</RequireRole>} />
        ))}
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
