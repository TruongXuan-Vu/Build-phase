import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client.ts'
import { vnClock } from '../data/dates'

const schoolQuery = {
  queryKey: ['/api/v1/school'],
  queryFn: async () => {
    const school = await api.get('/api/v1/school')
    return { ...school, skew: new Date(school.now).getTime() - Date.now() }
  },
}
export const useSchool = () => useQuery(schoolQuery)

export function usePeriodLabel(): (n: number) => string {
  const { data } = useSchool()
  return (n) => data?.periods.find((p) => p.period === n)?.label ?? `Tiết ${n}`
}

export function useNow() {
  const { data } = useSchool()
  const skew = data?.skew ?? 0
  const [at, setAt] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setAt(Date.now()), 15_000)
    return () => clearInterval(t)
  }, [])
  return { at: at + skew, ...vnClock(at + skew) }
}
