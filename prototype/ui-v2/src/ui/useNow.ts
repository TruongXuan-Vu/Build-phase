import { useEffect, useState } from 'react'

const fixed = (() => {
  const m = /^(\d{1,2}):(\d{2})$/.exec(new URLSearchParams(location.search).getAll('now').at(-1) ?? '')
  return m ? Number(m[1]) * 60 + Number(m[2]) : null
})()
export const nowMinutes = () => fixed ?? read()
const read = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes() }
export function useNow(): number {
  const [m, setM] = useState(() => fixed ?? read())
  useEffect(() => {
    if (fixed !== null) return
    const id = setInterval(() => setM(read()), 20_000)
    return () => clearInterval(id)
  }, [])
  return m
}
