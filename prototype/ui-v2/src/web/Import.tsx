import { useEffect, useRef, useState } from 'react'
import { Icon } from '../ui/Icon'
import { Badge, Banner, Button, Dialog } from '../ui/kit'
import { fx, T, tLabel, teacherName } from '../data/school'
import { num1, periodLabel, DAY_NAMES } from '../data/dates'
import { TODAY_COMMITTED, TODAY_PKG } from '../data/scenario'
import { useStore } from '../state/store'
import { DataChange } from './DataChange'

const FILES = [
  { n: 'thoi-khoa-bieu-hoc-ki-1-lan-5-tuan-13.xls', k: 'Thời khóa biểu', d: 'Lần 5 · tuần 13' },
  { n: 'phan-cong-chuyen-mon-lan-3.xls', k: 'Bảng phân công', d: 'Lần 3' },
  { n: 'phan-cong-chuyen-mon-lan-4.docx', k: 'Bảng phân công', d: 'Lần 4' },
]
const R = fx.review
const nLessons = fx.stats.lessons
const READ_STEPS = [
  `Đang đọc thời khóa biểu… tìm thấy ${fx.classes.length} lớp, ${nLessons} tiết có giáo viên`,
  `Đang đọc bảng phân công Lần 3… ${fx.teachers.filter((t) => t.inAssignment).length} giáo viên`,
  `Đang đọc bảng phân công Lần 4… ${R.diff.changed.length + R.diff.addedCount + R.diff.removedCount} dòng khác Lần 3`,
  `Đang khớp tên tắt trên thời khóa biểu với giáo viên… ${R.aliasQuestions.length + R.unmatched.length} chỗ chưa chắc`,
  'Đang kiểm tra các ca dạy thay đã chốt với thời khóa biểu mới…',
]
const conflictCases = TODAY_PKG.filter((p) => TODAY_COMMITTED.has(p.key)).map((p) => {
  const cur = p.plans.find((x) => x.kind === p.recommended)!
  const alt = p.candidates.find((c) => c.id !== cur.who) ?? p.candidates[0]
  return { key: p.key, cell: p.cell, cur, alt }
})

export function ImportView() {
  const { s, d } = useStore()
  const im = s.imp
  const [drag, setDrag] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [old, setOld] = useState(false) // sau khi áp dụng: phần đối chiếu lần nạp chỉ mở khi cần xem lại
  const inRef = useRef<HTMLInputElement>(null)
  const start = () => {
    d({ t: 'imp', v: { phase: 'reading', progress: 0, files: 3 } })
  }
  useEffect(() => {
    if (im.phase !== 'reading' || s.instant) return
    const id = setInterval(() => d({ t: 'imp', v: { progress: Math.min(1, im.progress + 0.2) } }), 600)
    return () => clearInterval(id)
  }, [im.phase, im.progress, s.instant, d])
  useEffect(() => { if (im.phase === 'reading' && im.progress >= 1 && !s.instant) d({ t: 'imp', v: { phase: 'review' } }) }, [im.progress, im.phase, s.instant, d])

  const total = R.aliasQuestions.length + R.unmatched.length
  const answered = Object.keys(im.answers).filter((k) => k !== 'all').length
  const left = im.answers.all ? 0 : total - answered
  const acceptAll = () => d({ t: 'imp', v: { answers: { ...im.answers, all: 'done' } } })

  if (im.phase === 'idle') {
    return (
      <section className="surface space-y-4 p-5" aria-label="Nhập dữ liệu">
        <div><h2 className="text-xl font-extrabold">Nhập thời khóa biểu và bảng phân công</h2><p className="text-ink-2">Thả cả ba file một lần. Trợ lý đọc, so sánh các lần phân công và chỉ hỏi những chỗ chưa chắc.</p></div>
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); start() }}
          className={`flex min-h-64 flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed p-6 text-center ${drag ? 'border-ink bg-neutral-bg' : 'border-ink-3 bg-white'}`}>
          <span className="grid size-16 place-items-center rounded-full bg-neutral-bg text-ink"><Icon n="upload" size={30} /></span>
          <p className="text-lg font-bold">Kéo và thả file vào đây</p>
          <p className="text-ink-2">Chấp nhận file .xls và .docx. Dữ liệu ở bản thử này đã được ẩn danh.</p>
          <input ref={inRef} type="file" multiple accept=".xls,.xlsx,.docx" className="sr-only" aria-label="Chọn file" onChange={start} />
          <Button v="primary" big icon="file" onClick={() => inRef.current?.click()}>Chọn file</Button>
          <button type="button" onClick={start} className="min-h-11 text-sm font-semibold text-ink underline">Dùng ba file mẫu của kịch bản</button>
        </div>
      </section>
    )
  }
  return (
    <div className="space-y-3">
      <section className="surface p-4" aria-label="Các file đã nhận">
        <div className="flex flex-wrap items-center gap-2">
          {FILES.map((f) => (
            <span key={f.n} className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-3 py-2 text-[13px]"><Icon n="file" size={16} className="text-ink-2" /><span><b>{f.k}</b> · {f.d}<span className="block text-ink-3">{f.n}</span></span></span>
          ))}
        </div>
        {im.phase === 'reading' && (
          <div className="mt-4" aria-live="polite">
            <div className="h-3 overflow-hidden rounded-full bg-progress-track" role="progressbar" aria-valuenow={Math.round(im.progress * 100)} aria-valuemin={0} aria-valuemax={100} aria-label="Tiến độ đọc file"><div className="h-full rounded-full bg-progress transition-[width] duration-500" style={{ width: `${Math.round(im.progress * 100)}%` }} /></div>
            <ul className="mt-3 space-y-1.5">
              {READ_STEPS.map((t, i) => {
                const done = i < Math.floor(im.progress * READ_STEPS.length)
                return <li key={t} className="flex items-start gap-2">{done ? <Icon n="check" size={16} className="mt-0.5 text-committed" /> : <span className="mt-1 size-3.5 animate-spin rounded-full border-2 border-ink-3 border-t-transparent" aria-hidden />}<span className={done ? '' : 'font-semibold'}>{t}</span></li>
              })}
            </ul>
            {s.instant && <Button v="secondary" className="mt-3" onClick={() => d({ t: 'imp', v: { phase: 'review', progress: 1 } })}>Xem kết quả</Button>}
          </div>
        )}
      </section>

      {im.phase === 'applied' && (
        <Banner tone="committed" title="Đã áp dụng thời khóa biểu mới từ 07/12/2026">
          {conflictCases.length} ca dạy thay đã chốt bị ảnh hưởng đã được lập lại phương án và gửi cho tổ trưởng. {R.diff.changed.length} thay đổi giữa Lần 3 và Lần 4 đã được ghi nhận.
        </Banner>
      )}
      {im.phase === 'applied' && <DataChange />}
      {im.phase === 'applied' && (
        <section className="surface flex flex-wrap items-center gap-3 p-4" aria-label="Lần nạp đầu học kỳ">
          <p className="min-w-0 flex-1 text-[14px] text-ink-2"><b className="text-ink">Lần nạp đầu học kỳ: đã xong (07/12/2026).</b> Các chỗ cần xác nhận đã theo lựa chọn của bạn hoặc gợi ý của trợ lý. Không còn việc gì ở phần này.</p>
          <Button icon={old ? 'x' : 'eye'} aria-expanded={old} onClick={() => setOld((x) => !x)}>{old ? 'Ẩn lần nạp' : 'Xem lại lần nạp'}</Button>
        </section>
      )}

      {(im.phase === 'review' || (im.phase === 'applied' && old)) && (
        <>
          <section className="surface p-4" aria-labelledby="imp-1">
            <div className="flex flex-wrap items-center gap-2">
              <h3 id="imp-1" className="mr-auto text-lg font-bold">1. Cần bạn xác nhận <span className="ml-1 text-ink-2">({total} chỗ)</span></h3>
              {im.phase === 'review' && <Button v="secondary" icon="check" onClick={acceptAll} disabled={left === 0}>Chọn theo gợi ý của trợ lý cho tất cả</Button>}
            </div>
            <p className="text-ink-2">Hai nhóm: {R.aliasQuestions.length} tên tắt khớp được với nhiều giáo viên, và {R.unmatched.length} người có tiết trên thời khóa biểu nhưng chưa có trong bảng phân công.</p>
            <ul className="mt-3 space-y-2">
              {R.aliasQuestions.slice(0, 3).map((q, i) => {
                const id = `a${i}`
                const val = im.answers[id] ?? (im.answers.all ? q.candidates[0] : '')
                return (
                  <li key={id} className="rounded-xl border border-line bg-white p-3">
                    <fieldset>
                      <legend className="font-bold">Tên tắt "{T.get(q.alias)?.alias}" (dạy {q.lessons} tiết, lớp {q.classes.join(', ')}) là giáo viên nào?</legend>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {q.candidates.slice(0, 3).map((c, j) => (
                          <label key={c} className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border px-3 text-[14px] font-semibold ${val === c ? 'border-ink bg-neutral-bg ring-2 ring-ink' : 'border-line bg-white'}`}>
                            <input type="radio" name={id} checked={val === c} disabled={im.phase === 'applied'} onChange={() => d({ t: 'imp', v: { answers: { ...im.answers, [id]: c } } })} />{teacherName(c)}{j === 0 && <Badge tone="proposed">Gợi ý</Badge>}
                          </label>
                        ))}
                      </div>
                    </fieldset>
                  </li>
                )
              })}
              {R.unmatched.slice(0, 2).map((u, i) => (
                <li key={u.person} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white p-3">
                  <p className="min-w-0 flex-1"><b>{teacherName(u.person)}</b> có {u.lessons} tiết ({u.classes.length > 4 ? `${u.classes.length} lớp` : u.classes.join(', ')}) nhưng không có trong bảng phân công.<span className="block text-[13px] text-ink-2">Gợi ý: thêm vào danh sách giáo viên, chưa có số tiết định mức.</span></p>
                  <Badge tone={im.answers.all || im.answers[`u${i}`] ? 'committed' : 'pending'}>{im.answers.all || im.answers[`u${i}`] ? 'Đã chọn: thêm' : 'Chưa xác nhận'}</Badge>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[13px] text-ink-2">Còn {total - 5 > 0 ? total - 5 : 0} chỗ tương tự, xem sau khi bấm "Chọn theo gợi ý".</p>
          </section>

          <section className="surface p-4" aria-labelledby="imp-2">
            <h3 id="imp-2" className="text-lg font-bold">2. Khác biệt giữa Lần 3 và Lần 4</h3>
            <p className="text-ink-2">{R.diff.changed.length} giáo viên đổi số tiết, {R.diff.addedCount} dòng mới, {R.diff.removedCount} dòng bị bỏ.</p>
            <div className="mt-2 overflow-x-auto rounded-xl border border-line bg-white">
              <table className="w-full min-w-[520px] text-left text-[14px]">
                <caption className="sr-only">Các giáo viên đổi số tiết giữa Lần 3 và Lần 4</caption>
                <thead className="bg-neutral-bg text-[13px] text-ink-2"><tr><th scope="col" className="px-3 py-2">Giáo viên</th><th scope="col" className="px-3 py-2">Tiết dạy Lần 3</th><th scope="col" className="px-3 py-2">Tiết dạy Lần 4</th><th scope="col" className="px-3 py-2">Thay đổi</th></tr></thead>
                <tbody>
                  {R.diff.changed.slice(0, 6).map((c) => {
                    const dlt = Math.round((c.teachingTo - c.teachingFrom) * 10) / 10
                    return <tr key={c.teacher} className="border-t border-line"><th scope="row" className="px-3 py-2 font-semibold">{tLabel(c.teacher)}</th><td className="px-3 py-2">{num1(c.teachingFrom)}</td><td className="px-3 py-2">{num1(c.teachingTo)}</td><td className="px-3 py-2 font-bold">{dlt > 0 ? '+' : ''}{num1(dlt)} tiết</td></tr>
                  })}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-[13px] text-ink-2">Còn {Math.max(0, R.diff.changed.length - 6)} giáo viên khác. Thời khóa biểu chỉ có Lần 5, nên khác biệt Lần 3 và Lần 4 chỉ tính trên số tiết, chưa tính theo từng tiết.</p>
          </section>

          <section className="surface p-4" aria-labelledby="imp-3">
            <h3 id="imp-3" className="text-lg font-bold">3. Ca dạy thay đã chốt bị ảnh hưởng ({conflictCases.length})</h3>
            <p className="text-ink-2">Thời khóa biểu mới làm người dạy thay đang có tiết khác cùng lúc. Trợ lý đã lập lại phương án.</p>
            <ul className="mt-2 space-y-2">
              {conflictCases.map((c) => (
                <li key={c.key} className="grid gap-2 rounded-xl border border-line bg-white p-3 md:grid-cols-[1fr_auto_1fr] md:items-center">
                  <p><b>Lớp {c.cell.class} · {DAY_NAMES[c.cell.day]} · {periodLabel(c.cell.period)}</b><span className="block text-ink-2">Đang chốt: {c.cur.kind === 'sub' ? tLabel(c.cur.who) + ' dạy thay' : 'Đổi tiết với ' + tLabel(c.cur.who)} <Badge tone="danger" icon="warn">Trùng tiết</Badge></span></p>
                  <Icon n="right" className="hidden text-ink-3 md:block" />
                  <p><b>Đề xuất lập lại</b><span className="block text-ink-2">{tLabel(c.alt.id)} dạy thay · {c.alt.reasons.slice(0, 2).join(' · ')}</span></p>
                </li>
              ))}
            </ul>
          </section>

          {im.phase === 'review' && (
            <div className="surface sticky bottom-4 z-20 flex flex-wrap items-center gap-3 p-3">
              <p className="min-w-0 flex-1 font-semibold">{left > 0 ? `Còn ${left} chỗ chưa xác nhận. Bạn vẫn có thể áp dụng, các chỗ đó sẽ theo gợi ý của trợ lý.` : 'Đã xác nhận xong. Sẵn sàng áp dụng từ 07/12/2026.'}</p>
              <Button v="primary" big icon="check" onClick={() => setConfirm(true)}>Áp dụng</Button>
            </div>
          )}
        </>
      )}
      {confirm && (
        <Dialog title="Áp dụng thời khóa biểu mới?" onClose={() => setConfirm(false)} actions={<><Button onClick={() => setConfirm(false)}>Để sau</Button><Button v="primary" icon="check" onClick={() => { setConfirm(false); d({ t: 'imp', v: { phase: 'applied', answers: { ...im.answers, all: 'done' } } }) }}>Áp dụng</Button></>}>
          <p>Thời khóa biểu mới có hiệu lực từ Thứ Hai 07/12/2026. {conflictCases.length} ca đã chốt sẽ được lập lại phương án và gửi cho tổ trưởng.</p>
          <p className="mt-2 font-bold text-danger">Không hoàn tác được. Muốn quay về bản cũ, bạn phải nhập lại file cũ.</p>
        </Dialog>
      )}
    </div>
  )
}
