import type { View } from '../state/nav'
import { HistoryPage } from './History'

export function PageView({ id, mobile }: { view: View; id: string | null; mobile?: boolean }) {
  return <HistoryPage id={id} mobile={mobile} />
}
