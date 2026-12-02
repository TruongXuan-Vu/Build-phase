import { Icon } from '../ui/Icon'
import { Badge, Banner, Button } from '../ui/kit'
import { fx, tLabel } from '../data/school'
import { useStore } from '../state/store'

/** Ví dụ một thay đổi quản trị nói với trợ lý sau khi đã nạp dữ liệu: đổi giáo viên dạy Toán một lớp từ 14/12/2026. */
export const CHANGE = (() => {
  const c = fx.cells.find((x) => x.kind === 'lesson' && x.subject === 'toan' && x.teachers.length === 1)!
  const from = c.teachers[0]
  const to = fx.teachers.find((t) => t.id !== from && t.mainSubject === 'toan' && t.inTimetable)!
  const n = fx.cells.filter((x) => x.class === c.class && x.subject === 'toan' && x.teachers.includes(from)).length
  const clash = fx.cells.filter((x) => x.class === c.class && x.subject === 'toan' && x.teachers.includes(from)).filter((x) => fx.cells.some((y) => y.teachers.includes(to.id) && y.day === x.day && y.period === x.period)).length
  return { cls: c.class, from, to: to.id, n, clash, loadTo: to.total, text: `Từ 14/12, Toán lớp ${c.class} chuyển cho ${tLabel(to.id)}` }
})()

/** Sau khi trường đã nạp dữ liệu (go-production), sửa nhỏ làm qua trợ lý: trợ lý soạn thay đổi, người quản trị xem trước rồi áp dụng.
 *  Không phải sửa file Excel rồi nạp lại. Nạp lại cả file chỉ dùng cho học kỳ mới. */
export function DataChange() {
  const { s, d } = useStore()
  const st = s.dataChange
  const C = CHANGE
  return (
    <section className="surface space-y-3 p-4" aria-labelledby="dc-h">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="dc-h" className="mr-auto text-lg font-semibold">Sửa dữ liệu qua trợ lý</h2>
        <Badge tone="committed" icon="check">Dữ liệu đang dùng: học kỳ I, từ 07/12/2026</Badge>
      </div>
      {st === 'none' && (
        <p className="text-[14px] text-ink-2">Đổi phân công, thêm giáo viên, đổi tiết… bạn nói với trợ lý ở khung bên trái, ví dụ <b className="text-ink">"{C.text}"</b>. Trợ lý soạn thay đổi và cho bạn xem trước; chỉ áp dụng khi bạn đồng ý.</p>
      )}
      {st === 'proposed' && (
        <div className="space-y-3 rounded-xl border-2 border-ink bg-white p-3">
          <p className="flex items-center gap-1.5 text-[13px] font-bold text-proposed-fg"><Icon n="spark" size={15} />Trợ lý soạn, chờ bạn xem</p>
          <div className="grid gap-2 md:grid-cols-[1fr_auto_1fr] md:items-center">
            <p className="rounded-lg bg-neutral-bg p-2.5 text-[14px]"><span className="block text-[12px] font-semibold text-ink-2">Trước</span>Toán lớp {C.cls}: {tLabel(C.from)} · {C.n} tiết/tuần</p>
            <Icon n="right" className="hidden text-ink-3 md:block" />
            <p className="rounded-lg bg-ok-bg p-2.5 text-[14px] text-ok-fg"><span className="block text-[12px] font-semibold">Sau, từ Thứ Hai 14/12/2026</span>Toán lớp {C.cls}: {tLabel(C.to)} · {C.n} tiết/tuần</p>
          </div>
          <ul className="space-y-1 text-[14px] text-ink">
            <li className="flex gap-1.5"><Icon n={C.clash ? 'warn' : 'check'} size={16} className={`mt-0.5 shrink-0 ${C.clash ? 'text-warn-fg' : 'text-committed'}`} />{C.clash ? `${C.clash} tiết trùng giờ với lịch hiện có của ${tLabel(C.to)}: trợ lý đề xuất đổi tiết, tổ trưởng sẽ được hỏi` : `Không trùng giờ với lịch của ${tLabel(C.to)}`}</li>
            <li className="flex gap-1.5"><Icon n={C.loadTo + C.n > 19 ? 'warn' : 'check'} size={16} className={`mt-0.5 shrink-0 ${C.loadTo + C.n > 19 ? 'text-warn-fg' : 'text-committed'}`} />Định mức của {tLabel(C.to)}: {C.loadTo} → {C.loadTo + C.n} tiết/tuần{C.loadTo + C.n > 19 ? ' (vượt 19)' : ''}</li>
            <li className="flex gap-1.5"><Icon n="check" size={16} className="mt-0.5 shrink-0 text-committed" />Thời khóa biểu lớp và hai giáo viên được cập nhật; giáo viên được báo</li>
          </ul>
          <div className="flex flex-wrap gap-2">
            <Button v="primary" icon="check" onClick={() => d({ t: 'patch', v: { dataChange: 'applied' } })}>Áp dụng thay đổi</Button>
            <Button v="secondary" onClick={() => d({ t: 'patch', v: { dataChange: 'none' } })}>Bỏ</Button>
          </div>
        </div>
      )}
      {st === 'applied' && (
        <Banner tone="committed" title="Đã áp dụng: đổi giáo viên Toán lớp từ 14/12/2026" action={<Button v="secondary" icon="left" onClick={() => d({ t: 'patch', v: { dataChange: 'none' } })}>Hoàn tác</Button>}>
          Ghi vào Nhật ký. Hoàn tác được tới khi thay đổi có hiệu lực (Thứ Hai 14/12/2026).
        </Banner>
      )}
      <p className="text-[13px] text-ink-2">Nạp lại cả file chỉ cần khi sang học kỳ mới hoặc trường làm lại thời khóa biểu.</p>
    </section>
  )
}
