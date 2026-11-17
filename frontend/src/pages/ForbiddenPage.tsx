import { Link } from 'react-router'

export default function ForbiddenPage() {
  return (
    <section role="alert">
      <h1 className="text-3xl font-bold">403</h1>
      <p className="mt-2 text-slate-600">Bạn không có quyền truy cập trang này.</p>
      <Link to="/" className="mt-4 inline-block text-blue-600 underline">
        Về trang chủ
      </Link>
    </section>
  )
}
