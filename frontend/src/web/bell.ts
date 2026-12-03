import { useApi } from '../api/queries.ts'
import { navFor, type View } from '../state/nav'
import { useMe } from '../state/session'

export function useBell(): { n: number; target: View } {
  const me = useMe()
  const n = (useApi('/api/v1/threads').data ?? []).filter((t) => t.group === 'need_action').length
  const pages = navFor(me.role).map((x) => x.v)
  const target = n === 0 ? 'history' : 'leave'
  return { n, target: pages.includes(target) ? target : pages.includes('todo') ? 'todo' : pages[0] }
}
