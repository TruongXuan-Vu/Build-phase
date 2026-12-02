import { useEffect, useState } from 'react'
import { WebShell } from './web/Shell'
import { MobileShell } from './mobile/Shell'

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
  return mobile ? <MobileShell /> : <WebShell />
}
