import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import { useApi } from '../api/queries.ts'
import { useWrite } from '../cards/useWrite'
import { fmtAt } from '../data/dates'
import { Icon } from '../ui/Icon'
import { Button, Dialog } from '../ui/kit'
import { Loaded } from '../ui/Query'

export function MemoryDialog({ onClose }: { onClose: () => void }) {
  const q = useApi('/api/v1/assistant/memory')
  const { busy, write } = useWrite()
  return createPortal(
    <Dialog title="Trợ lý nhớ gì về bạn" onClose={onClose} actions={<>
      <Button disabled={busy || !q.data?.length} onClick={() => void write(() => api.delete('/api/v1/assistant/memory'), 'Trợ lý đã quên hết về bạn.')}>Quên hết</Button>
      <Button onClick={onClose}>Đóng</Button>
    </>}>
      <p className="mb-3 text-[14px]">Bạn chỉ có một cuộc trò chuyện với trợ lý, không cần mở phiên mới. Trao đổi cũ được tự tóm tắt thành các điều dưới đây; xóa điều nào thì trợ lý thôi dùng điều đó.</p>
      <Loaded q={q} label="trí nhớ của trợ lý">{(items) => items.length ? (
        <ul className="divide-y divide-divider rounded-xl border border-line bg-white">{items.map((m) => (
          <li key={m.id} className="flex items-center gap-2 px-3 py-1.5 text-[14px] text-ink"><span className="flex-1">{m.text}<span className="block text-xs text-ink-2">{fmtAt(m.created_at)}</span></span>
            <button type="button" disabled={busy} aria-label={`Quên: ${m.text}`} onClick={() => void write(() => api.delete('/api/v1/assistant/memory/{memory_id}', { path: { memory_id: m.id } }), 'Trợ lý đã quên điều này.')} className="grid size-11 place-items-center rounded-lg text-ink-2 hover:bg-neutral-bg"><Icon n="x" size={16} /></button></li>))}</ul>
      ) : <p className="rounded-xl bg-neutral-bg p-3 text-[14px]">Trợ lý chưa nhớ điều gì về bạn.</p>}</Loaded>
    </Dialog>, document.body)
}
