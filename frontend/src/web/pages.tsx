import type { ComponentType } from 'react'
import type { View } from '../state/nav'
import { AccountsPage } from './Accounts'
import { AuditPage } from './Audit'
import { DataPage } from './DataChange'
import { HistoryPage } from './History'
import { MinePage } from './Mine'
import { OverviewPage } from './Overview'
import { ReportPage } from './Report'
import { RequestsPage } from './Requests'
import { TodoPage } from './Todo'
import { WeekBoard } from './WeekBoard'

interface PageProps { id: string | null; mobile?: boolean }

const TimetablePage = ({ mobile }: PageProps) => <WeekBoard mobile={mobile} />

const PAGES: Record<View, ComponentType<PageProps>> = {
  overview: OverviewPage, timetable: TimetablePage, leave: RequestsPage, mine: MinePage, todo: TodoPage,
  history: HistoryPage, report: ReportPage, data: DataPage, accounts: AccountsPage, audit: AuditPage,
}

export function PageView({ view, ...props }: PageProps & { view: View }) {
  const Page = PAGES[view]
  return <Page {...props} />
}
