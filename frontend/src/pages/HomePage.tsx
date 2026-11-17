import { APP_NAME } from '../lib/config.ts'

export default function HomePage() {
  return (
    <section>
      <h1 className="text-3xl font-bold">{APP_NAME}</h1>
      <p className="mt-2 text-slate-600">Trợ lý điều phối vắng mặt và dạy thay.</p>
      <p className="mt-6 text-sm text-slate-500">
        Khung giao diện ban đầu. Đăng nhập và các màn hình nghiệp vụ sẽ thêm ở các PR sau.
      </p>
    </section>
  )
}
