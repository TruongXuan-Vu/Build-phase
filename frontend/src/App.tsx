import { useEffect, useState } from 'react'
import { ChatProvider } from './chat/ChatProvider'
import { MobileShell } from './mobile/Shell'
import { useSession } from './state/session'
import { LoginScreen } from './ui/Account'
import { Button, EmptyState, Skeleton } from './ui/kit'
import { WebShell } from './web/Shell'

function useIsMobile() {
  const q = '(max-width: 767px)'
  const [m, setM] = useState(() => matchMedia(q).matches)
  useEffect(() => {
    const mq = matchMedia(q)
    const f = () => setM(mq.matches)
    mq.addEventListener('change', f)
    return () => mq.removeEventListener('change', f)
  }, [])
  return m
}

export default function App() {
  const mobile = useIsMobile()
  const { user, choosing, status, retry } = useSession()
  if (user && !choosing) {
    const Shell = mobile ? MobileShell : WebShell
    return <ChatProvider key={`${user.id}|${user.role}`}><Shell /></ChatProvider>
  }
  if (status === 'loading') return <main className="mx-auto max-w-5xl space-y-4 p-6" aria-busy="true" aria-label="Đang mở lại phiên làm việc"><Skeleton className="h-12" /><Skeleton className="h-[480px]" /></main>
  if (status === 'offline') return <main className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center p-4"><EmptyState icon="warn" title="Không kết nối được máy chủ" text="Bạn kiểm tra mạng rồi thử lại. Phiên đăng nhập của bạn vẫn còn." action={<Button v="primary" onClick={retry}>Thử lại</Button>} /></main>
  return <LoginScreen />
}
