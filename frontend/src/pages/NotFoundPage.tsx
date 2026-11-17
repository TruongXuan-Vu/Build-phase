import { Link } from 'react-router'

export default function NotFoundPage() {
  return (
    <section>
      <h1 className="text-3xl font-bold">404</h1>
      <p className="mt-2 text-slate-600">Không tìm thấy trang bạn yêu cầu.</p>
      <Link to="/" className="mt-4 inline-block text-blue-600 underline">
        Về trang chủ
      </Link>
    </section>
  )
}
