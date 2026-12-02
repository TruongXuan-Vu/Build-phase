import type { ReactNode } from 'react'
import { messageOf } from '../cards/useWrite'
import { Banner, Button, Skeleton } from './kit'

interface Q<T> { data: T | undefined; isPending: boolean; error: Error | null; refetch: () => unknown }

export function Loaded<T>({ q, label, height = 'h-40', children }: { q: Q<T>; label: string; height?: string; children: (data: T) => ReactNode }) {
  if (q.data === undefined) {
    if (q.error) return <Banner tone="danger" title={`Chưa tải được ${label}`} action={<Button onClick={() => void q.refetch()}>Thử lại</Button>}>{messageOf(q.error)}</Banner>
    return <div aria-busy="true" aria-label={`Đang tải ${label}`}><Skeleton className={height} /></div>
  }
  return (
    <>
      {q.error && <div className="mb-3"><Banner tone="pending" title="Số liệu có thể đã cũ" action={<Button onClick={() => void q.refetch()}>Thử lại</Button>}>{messageOf(q.error)}</Banner></div>}
      {children(q.data)}
    </>
  )
}
