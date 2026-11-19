import { Link } from 'react-router'
import { BTN } from '../cards/styles.ts'

export default function NotFoundPage() {
  return (
    <section aria-labelledby="nf-h" className="mx-auto mt-16 w-full max-w-md px-4">
      <h1 id="nf-h" className="m-0 text-2xl font-semibold">
        Không tìm thấy trang
      </h1>
      <p className="mt-2 text-muted-foreground">Địa chỉ này không có trong ứng dụng, hoặc trang đã được chuyển đi.</p>
      <Link to="/" className={`${BTN.primary} mt-4 no-underline`}>
        Về Trợ lý
      </Link>
    </section>
  )
}
