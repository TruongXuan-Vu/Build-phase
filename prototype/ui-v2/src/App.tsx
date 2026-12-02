import { useEffect, useState } from 'react'
import { WebShell } from './web/Shell'
import { MobileShell } from './mobile/Shell'
import { LoginScreen } from './ui/Account'
import { useStore } from './state/store'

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
  const { s } = useStore()
  if (!s.authed) return <LoginScreen />
  return mobile ? <MobileShell /> : <WebShell />
}
