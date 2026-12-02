import { isBGH } from '../data/types'
import { ABSENT, COVER_REQ, LEAVE_TEXT, STAFF, TODAY_PKG, TODAY_COMMITTED, openSlots } from '../data/scenario'
import { nowMinutes } from '../ui/useNow'
import { tLabel } from '../data/school'
import { BELL, DAY_NAMES, dateOf, fmt, hhmm, periodLabel } from '../data/dates'
import { AGENT_STEPS, coverOpen, leaveDate, leaveScope, pkg, type State } from './store'
import { exceptionKeys, unusedPrefs } from './derive'
import { CHANGE } from '../web/DataChange'

export interface Msg {
  id: string
  from: 'user' | 'agent'
  text?: string
  steps?: { text: string; done: boolean }[]
  cite?: { label: string; text: string }
  chips?: { label: string; act: string }[]
}

export const CITE = {
  label: 'Điều 42 khoản 1, Luật Bảo hiểm xã hội',
  text: 'Người lao động được hưởng chế độ ốm đau khi nghỉ việc để điều trị bệnh mà không phải bệnh nghề nghiệp. Quy chế của trường: nghỉ ốm cần đính kèm giấy khám.',
}

const todayLine = () => {
  const n = TODAY_PKG.length
  const open = TODAY_PKG.filter((p) => !TODAY_COMMITTED.has(p.key)).length
  return { n, open }
}

/** Nội dung hội thoại "đã ổn định" theo vai trò và bước của kịch bản (hàm thuần: liên kết sâu dựng lại được). */
export function transcript(s: State): Msg[] {
  const out: Msg[] = []
  const { n, open } = todayLine()
  const L = s.leave
  const exc = exceptionKeys(s)
  if (s.role === 'teacher') {
    const cr = COVER_REQ, cw = `lớp ${cr.cell.class}, ${DAY_NAMES[cr.day]} ${fmt(dateOf(0, cr.day))} ${periodLabel(cr.cell.period).toLowerCase()}`
    const coverLine = s.cover.reply === 'pending' ? ` Tổ trưởng phân công bạn dạy thay ${cw} cho ${tLabel(cr.from)}; bạn xác nhận, hoặc từ chối kèm lý do, ở trang Việc cần trả lời.` : s.cover.reply === 'accepted' ? ` Bạn đã xác nhận dạy thay ${cw}.` : s.cover.reply === 'exempt' ? ` Bạn đã xin miễn tiết dạy thay ${cw}; tổ trưởng đang tìm người khác.` : ''
    out.push({ id: 'b', from: 'agent', text: `Chào bạn. Hôm nay (Thứ Tư, 02/12/2026) bạn có 3 tiết.${coverLine} Bạn cần mình giúp gì?`, chips: L.phase === 'idle' ? [...(s.cover.reply === 'pending' ? [{ label: 'Xem tiết được phân công', act: 'coverView' }] : []), { label: LEAVE_TEXT, act: 'startLeave' }] : undefined })
    if (L.phase !== 'idle') {
      out.push({ id: 'u1', from: 'user', text: L.text })
      out.push({ id: 'a1', from: 'agent', steps: AGENT_STEPS.map((t, i) => ({ text: t, done: L.phase !== 'drafting' || i < s.agent.done })) })
    }
    if (L.phase === 'draft' || L.phase === 'submitted' || L.phase === 'committed') {
      out.push({ id: 'a2', from: 'agent', text: `Đơn ${L.type.toLowerCase()} ${leaveDate(s)} (${leaveScope(s)}) đã soạn xong, có ${pkg(s).length} tiết bị ảnh hưởng. Ngày, buổi, loại nghỉ và lý do bạn sửa được trong chi tiết đơn. Tổ trưởng và Ban Giám hiệu sẽ bố trí người dạy; bạn không cần tìm người. Nếu muốn, bạn gợi ý giờ dạy bù cho từng tiết trong chi tiết đơn rồi gửi.`, cite: CITE, chips: L.phase === 'draft' ? [{ label: 'Xem chi tiết đơn', act: 'detail' }, { label: 'Gửi đơn', act: 'submit' }] : undefined })
    }
    if (L.phase === 'submitted') out.push({ id: 'a3', from: 'agent', text: `Đã gửi đơn ${Object.keys(L.pref).length ? `kèm ${Object.keys(L.pref).length} giờ dạy bù bạn gợi ý ` : ''}tới Ban Giám hiệu (Hiệu trưởng hoặc Phó hiệu trưởng duyệt). Mình sẽ báo bạn khi đơn được duyệt và tiết nào ai nhận. Nếu không cần nghỉ nữa, bạn rút đơn trong chi tiết đơn.` })
    if (L.phase === 'committed') out.push({ id: 'a3', from: 'agent', text: `Đơn của bạn đã được duyệt lúc 08:35. ${L.held.length ? `${pkg(s).length - L.held.length} tiết đã có người; ${L.held.length} tiết tổ trưởng đang chốt, có kết quả mình sẽ báo;` : `Cả ${pkg(s).length} tiết đã có người nhận;`} bạn xem ai nhận tiết nào trong chi tiết đơn và nhớ bàn giao bài trước ngày nghỉ.${unusedPrefs(s).length ? ` Có ${unusedPrefs(s).length} giờ dạy bù bạn gợi ý không được dùng; lý do ghi ở từng tiết trong chi tiết đơn.` : ''}`, chips: [{ label: 'Xem chi tiết đơn', act: 'detail' }] })
  } else if (s.role === 'head') {
    const first = openSlots(coverOpen(s), s.noshow).filter((x) => x.urgent && !s.picks[x.key] && BELL[x.cell.period][1] > nowMinutes()).sort((a, b) => a.cell.period - b.cell.period)[0]
    const lead = first ? ` Gấp nhất: lớp ${first.cell.class} ${periodLabel(first.cell.period).toLowerCase()}, vào lúc ${hhmm(BELL[first.cell.period][0])}; bạn phân công ở "Tiết cần người".` : ''
    out.push({ id: 'b', from: 'agent', text: `Chào bạn. ${n} tiết hôm nay cần người, ${open} chưa chốt.${lead} Mình đã tự nhắc giáo viên được bố trí và tự đánh dấu "đã dạy" các tiết không ai báo vắng.` })
    if (L.phase === 'submitted' || L.phase === 'committed') {
      const lead = `${tLabel(ABSENT)} (tổ của bạn) xin nghỉ ${leaveDate(s)}, ${pkg(s).length} tiết.`
      out.push({ id: 'a1', from: 'agent', text: L.phase === 'committed'
        ? `${lead} Ban Giám hiệu đã duyệt${L.held.length ? ` phần còn lại; ${L.held.length} tiết chờ bạn chốt người rồi mình báo giáo viên.` : ' cả gói.'}`
        : L.returned ? `${lead} Ban Giám hiệu trả gói lại cho bạn: “${L.returned}”. Sửa tiết đó rồi bấm "Gửi lại để duyệt".`
        : `${lead} Gói phương án đã gửi tới Ban Giám hiệu. Bạn chỉ cần xử lý ngoại lệ: ${exc.length ? `${exc.length} tiết người dạy thay chưa đúng chuyên môn` : 'hiện không có tiết nào cần xem'}.`,
        chips: exc.length && L.phase === 'submitted' ? [{ label: 'Mở tiết cần xem', act: 'openException' }] : undefined })
    } else out.push({ id: 'a1', from: 'agent', text: `Chưa có đơn nào mới trong tổ Ngữ văn.` })
  } else if (isBGH(s.role)) {
    if (L.phase === 'submitted') {
      out.push({ id: 'b', from: 'agent', text: `Chào bạn. Có 1 gói chờ bạn duyệt: ${tLabel(ABSENT)} ${L.type.toLowerCase()} ${leaveDate(s)}, ${pkg(s).length} tiết. ${exc.length ? `${exc.length} tiết chưa ổn: bạn duyệt được phần còn lại, tiết đó giữ lại chờ tổ trưởng chốt.` : 'Cả gói đã có người.'} Bạn xem trên thời khóa biểu, bấm vào ô để sửa; cần tổ trưởng làm lại thì bấm "Trả lại cho tổ trưởng".` })
    } else if (L.phase === 'committed') {
      out.push({ id: 'b', from: 'agent', text: `${L.approver === s.role ? 'Bạn' : STAFF[L.approver].name} đã duyệt gói của ${tLabel(ABSENT)} lúc 08:35. Mình đã báo cho 3 giáo viên và học sinh các lớp liên quan sẽ thấy lịch mới.` })
    } else out.push({ id: 'b', from: 'agent', text: `Chào bạn. Hiện chưa có gói nào chờ bạn duyệt. Hôm nay có ${n} tiết thay người, ${open} tiết chưa chốt do tổ trưởng xử lý.` })
  } else if (s.role === 'admin') {
    out.push({ id: 'b', from: 'agent', text: `Chào bạn. Thả file thời khóa biểu và bảng phân công vào khung bên phải. Mình sẽ đọc, đối chiếu hai lần phân công, và chỉ hỏi bạn những chỗ chưa chắc.` })
    if (s.imp.phase === 'review') out.push({ id: 'a1', from: 'agent', text: `Mình đọc xong 3 file. Có 3 nhóm việc cần bạn xem trước khi áp dụng. Phần còn lại mình đã khớp được.` })
    if (s.imp.phase === 'applied') out.push({ id: 'a1', from: 'agent', text: `Đã áp dụng thời khóa biểu mới từ 07/12/2026. Mình đã lập lại phương án cho các ca đã chốt bị ảnh hưởng và gửi cho người điều phối. Từ giờ, cần đổi phân công hay tiết học thì bạn cứ nói với mình, không cần sửa file rồi nạp lại.`, chips: s.dataChange === 'none' ? [{ label: CHANGE.text, act: 'dataChange' }] : undefined })
    if (s.dataChange === 'proposed') out.push({ id: 'a2', from: 'agent', text: 'Mình đã soạn thay đổi và kiểm tra trùng giờ, định mức. Bạn xem trước ở trang Dữ liệu trường rồi bấm "Áp dụng thay đổi"; chưa áp dụng thì chưa ai bị ảnh hưởng.' })
    if (s.dataChange === 'applied') out.push({ id: 'a2', from: 'agent', text: 'Đã áp dụng và báo hai giáo viên. Bạn hoàn tác được tới Thứ Hai 14/12/2026.' })
  }
  for (const e of s.extra) out.push({ id: `x${e.id}`, from: e.from, text: e.text })
  return out
}

export function selectionChips(s: State, selectedLabel: string | null): { label: string; act: string }[] {
  if (!selectedLabel) return []
  if (isBGH(s.role) || s.role === 'head') return [{ label: 'Vì sao đề xuất người này?', act: 'why' }, { label: 'Tìm người khác cho tiết này', act: 'other' }]
  return []
}
