import type { ReactElement } from 'react'
import { Route, Routes } from 'react-router'
import { PAGES } from './auth/access.ts'
import RequireRole from './auth/RequireRole.tsx'
import Layout from './components/Layout.tsx'
import HomePage from './pages/HomePage.tsx'
import LoginPage from './pages/LoginPage.tsx'
import NotFoundPage from './pages/NotFoundPage.tsx'
import {
  AdminPage,
  ApprovalsPage,
  CoordinationPage,
  DelegationsPage,
  DutiesPage,
  MyCasesPage,
} from './pages/RolePages.tsx'

// Trang nào ai được vào khai báo ở auth/access.ts (PAGES); ở đây chỉ nối `key` với màn hình.
const ELEMENTS: Record<string, ReactElement> = {
  home: <HomePage />,
  'my-cases': <MyCasesPage />,
  duties: <DutiesPage />,
  approvals: <ApprovalsPage />,
  coordination: <CoordinationPage />,
  delegations: <DelegationsPage />,
  admin: <AdminPage />,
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
