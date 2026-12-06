import { useMemo, useSyncExternalStore } from 'react'

export type View = 'overview' | 'timetable' | 'leave' | 'mine' | 'todo' | 'history' | 'report' | 'data' | 'accounts' | 'audit'
export interface NavItem { v: View; l: string; short: string; i: string }

const item = (v: View, l: string, short: string, i: string): NavItem => ({ v, l, short, i })
const overview = item('overview', 'Tổng quan', 'Tổng quan', 'home')
const timetable = item('timetable', 'Thời khóa biểu', 'Lịch', 'calendar')
const mine = item('mine', 'Đơn của tôi', 'Đơn', 'file')
const todo = item('todo', 'Việc cần trả lời', 'Trả lời', 'check')
const history = item('history', 'Lịch sử', 'Lịch sử', 'clock')
const report = item('report', 'Báo cáo', 'Báo cáo', 'chart')
const audit = item('audit', 'Nhật ký', 'Nhật ký', 'eye')
const approver = [overview, timetable, item('leave', 'Đơn cần duyệt', 'Cần duyệt', 'inbox'), mine, history, report, audit]

const NAV: Record<string, NavItem[]> = {
  teacher: [overview, timetable, mine, todo, history],
  dept_head: [overview, timetable, item('leave', 'Đơn trong tổ', 'Trong tổ', 'inbox'), mine, todo, history, report],
  bgh: approver,
  principal: approver.filter((x) => x !== mine),
  admin: [item('data', 'Dữ liệu trường', 'Dữ liệu', 'upload'), timetable, item('accounts', 'Tài khoản', 'Tài khoản', 'users'), report, audit],
}
const PHONE_TABS: Record<string, View[]> = { teacher: ['overview', 'mine', 'todo'], dept_head: ['overview', 'leave', 'todo'], bgh: ['overview', 'timetable', 'leave'], principal: ['overview', 'timetable', 'leave'], admin: ['data', 'timetable', 'accounts'] }
export function phoneNav(role: string): { bar: NavItem[]; rest: NavItem[] } {
  const nav = navFor(role), tabs = PHONE_TABS[role]
  return tabs ? { bar: nav.filter((x) => tabs.includes(x.v)), rest: nav.filter((x) => !tabs.includes(x.v)) } : { bar: nav, rest: [] }
}
export const navFor = (role: string): NavItem[] => NAV[role] ?? [overview, timetable]
export const rolesWith = (v: View): string[] => Object.keys(NAV).filter((r) => NAV[r].some((x) => x.v === v))

const subscribe = (f: () => void) => {
  addEventListener('hashchange', f)
  return () => removeEventListener('hashchange', f)
}

export const go = (view: View, id?: string) => {
  location.hash = `/${view}${id ? `/${encodeURIComponent(id)}` : ''}`
}

export const goChat = () => {
  location.hash = '/chat'
}

export function goHome() {
  window.history.replaceState(null, '', location.pathname + location.search)
  dispatchEvent(new HashChangeEvent('hashchange'))
}

export function leaveForbiddenPage(role: string) {
  const view = location.hash.replace(/^#\/?/, '').split('/')[0]
  if (view && view !== 'chat' && !navFor(role).some((x) => x.v === view)) goHome()
}

export function useRoute(): { view: View | null; id: string | null; chat: boolean } {
  const hash = useSyncExternalStore(subscribe, () => location.hash)
  return useMemo(() => {
    const [rawView, id] = hash.replace(/^#\/?/, '').split('/')
    if (rawView === 'chat') return { view: null, id: null, chat: true }
    return { view: (rawView || null) as View | null, id: id ? decodeURIComponent(id) : null, chat: false }
  }, [hash])
}
