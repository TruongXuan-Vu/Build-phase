import { Link } from 'react-router'
import { pagesFor } from '../auth/access.ts'
import { useAuth } from '../auth/useAuth.ts'
import { APP_NAME } from '../lib/config.ts'

export default function HomePage() {
  const { user } = useAuth()
  const pages = pagesFor(user?.role).filter((p) => p.path !== '/')
  return (
    <section>
      <h1 className="text-3xl font-bold">{APP_NAME}</h1>
      <p className="mt-2 text-slate-600">Trợ lý điều phối vắng mặt và dạy thay.</p>
      {user && (
        <p className="mt-4">
          Xin chào <strong>{user.name}</strong>, vai trò <code>{user.role}</code>.
        </p>
      )}
      {pages.length > 0 && (
        <ul className="mt-3 list-disc pl-6">
          {pages.map((p) => (
            <li key={p.key}>
              <Link to={p.path} className="text-blue-700 underline">
                {p.title}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
