import { useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import type { Card } from '../api/types.ts'
import { Icon } from '../ui/Icon'
import { Dialog } from '../ui/kit'
import { CardView } from './CardView'
import { useWrite } from './useWrite'

export function HandoverFile({ caseId }: { caseId: string }) {
  const { busy, write } = useWrite()
  const [draft, setDraft] = useState<Card | null>(null)
  const [error, setError] = useState('')
  const send = async (file: File | undefined) => {
    if (!file) return
    setError('')
    const r = await write(() => api.json('POST', `/api/v1/cases/${caseId}/handover/draft-file`, { raw: file, query: { filename: file.name } }), null)
    if (r.ok) setDraft(r.data as Card)
    else setError(r.error)
  }
  return (
    <div className="space-y-1.5">
      <label className={`inline-flex min-h-11 items-center gap-2 rounded-xl border border-input-edge bg-white px-4 text-sm font-semibold text-ink focus-within:ring-2 focus-within:ring-ink ${busy ? 'opacity-50' : 'cursor-pointer hover:bg-neutral-bg'}`}>
        <Icon n="upload" />{busy ? 'Trợ lý đang đọc giáo án…' : 'Bàn giao từ tệp giáo án'}
        <input type="file" accept=".docx,.pdf,.txt" disabled={busy} className="sr-only" data-action="handover_file" onChange={(e) => { void send(e.target.files?.[0]); e.target.value = '' }} />
      </label>
      <p className="text-[13px] text-ink-2">Tệp Word (.docx), PDF có chữ hoặc .txt, tối đa 5 MB. Trợ lý tách theo tiết, bạn xem lại rồi mới lưu.</p>
      {error && <p role="alert" className="text-[14px] font-semibold text-danger">{error}</p>}
      {draft && createPortal(<Dialog wide title={draft.title} onClose={() => setDraft(null)}><CardView card={draft} bare onDone={() => setDraft(null)} /></Dialog>, document.body)}
    </div>
  )
}
