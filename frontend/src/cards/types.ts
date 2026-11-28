// Kiểu dữ liệu của thẻ (card), luồng (thread) và sự kiện stream, khớp docs/card-schema.md và src/models/cards.py.
// Chỉ có kiểu: KHÔNG tự suy quyền ở frontend. Vẽ đúng `actions` server trả về; bấm là gọi `method` + `path` + body
// (điền `body_template` theo quy tắc ở docs/card-schema.md mục 4.1). Mã (`status.code`, `badge.tone`, `kind`) chỉ để
// chọn màu hoặc biểu tượng, KHÔNG in ra màn hình: luôn in `label`, `title`, `text`...

export type CardType =
  | 'own_request' // đơn của chính người xem
  | 'pending_approval' // đơn chờ duyệt (và dấu "đã được ... duyệt lúc ...")
  | 'period_plan' // phương án trọn ca theo tiết
  | 'replan' // lập lại phương án khi người thay xin miễn
  | 'assigned_to_me' // "Bạn được bố trí" (người thay)
  | 'makeup_pending' // tiết chờ dạy bù
  | 'delegation_draft' // ủy quyền duyệt
  | 'leave_draft' // bản nháp đơn do Trợ lý soạn (chỉ có trên stream, chưa lưu)
  | 'handover_notes' // ghi chú bàn giao bài dạy theo tiết đã lưu (người nghỉ sửa được; người điều phối xem)
  | 'handover_draft' // bản nháp ghi chú bàn giao do Trợ lý tách từ giáo án; là KẾT QUẢ của POST .../handover/draft, chưa lưu

export type Tone = 'neutral' | 'info' | 'success' | 'warning' | 'danger'

export interface Badge {
  label: string
  tone: Tone
}

export interface Fact {
  label: string
  value: string
}

export interface StatusRef {
  /** Mã để chọn màu, KHÔNG hiển thị. */
  code: string
  /** Nhãn tiếng Việt để hiển thị. */
  label: string
}

export interface PersonRef {
  id: string
  name: string
}

/** Một ứng viên dự phòng của đề xuất. */
export interface Alternative {
  teacher: PersonRef
  reason: string
}

/** Đề xuất cho một tiết (gợi ý tất định, không dùng LLM); chỉ là đề xuất, người điều phối chốt bằng nút. */
export interface Proposal {
  /** Null khi đề xuất dạy bù. */
  teacher: PersonRef | null
  makeup_date: string | null // YYYY-MM-DD
  reason: string
  /** Dự phòng theo cùng tiêu chí. */
  fallbacks: Alternative[]
  /** Thứ tự theo tiêu chí TẠM của pack (chờ trường xác nhận), không phải điểm số; hiện cho người dùng. */
  ranking_note: string | null
  /** Khi đề xuất dạy bù vì không ai cùng môn trống tiết: người trống tiết lên trông lớp (không phải người dạy thay). */
  supervisor?: PersonRef | null
  /** Mã cảnh báo, vd "exam_scheduled_in_affected_slot" (lớp có lịch kiểm tra tiết này). */
  warnings?: string[]
}

export interface PeriodRow {
  period_id: string
  date: string // YYYY-MM-DD
  /** Số tiết; null ở tiết đại diện cả ca (người nghỉ không có thời khóa biểu). */
  period: number | null
  class_name: string | null
  subject: string | null
  status: StatusRef
  /** Người đang được bố trí hoặc đã dạy tiết này. */
  current_teacher: PersonRef | null
  proposal: Proposal | null
  makeup_date: string | null
  /** Luôn null với người xin nghỉ. */
  exemption_reason: string | null
  /** "Dạy bù", "Có kiểm tra" (lịch kiểm tra) hoặc "Kiểm tra" (cần người điều phối chú ý). */
  tag: StatusRef | null
  /** Người xem đổi được người cho dòng này (sửa mục tương ứng trong body_template.assignments). */
  editable: boolean
  /** Chỉ ở thẻ assigned_to_me: lý do tiết này chưa báo xong được (vd chưa tới ngày dạy); null = báo được hoặc không áp dụng. */
  done_disabled_reason: string | null
}

export interface FactsBlock {
  type: 'facts'
  title: string | null
  rows: Fact[]
}

export interface PeriodRowsBlock {
  type: 'period_rows'
  title: string | null
  rows: PeriodRow[]
}

export interface CheckItem {
  title: string
  result: string
  level: 'ok' | 'warn'
}

export interface ChecksBlock {
  type: 'checks'
  title: string | null
  items: CheckItem[]
}

export interface CitationBlock {
  type: 'citation'
  source: string
  quote: string
  /** Đã đối chiếu với văn bản gốc. */
  verified: boolean
}

export interface ImpactNote {
  text: string
  tone: Tone
}

export interface ImpactNotesBlock {
  type: 'impact_notes'
  title: string | null
  items: ImpactNote[]
}

export interface TimelineEvent {
  text: string
  at: string // ISO 8601 UTC
  actor_id: string | null
}

export interface TimelineBlock {
  type: 'timeline'
  title: string | null
  events: TimelineEvent[]
}

export type Block = FactsBlock | PeriodRowsBlock | ChecksBlock | CitationBlock | ImpactNotesBlock | TimelineBlock

export type ActionKind = 'primary' | 'secondary' | 'danger'
export type InputKind = 'note' | 'date' | 'teacher_picker' | 'period_selection' | 'choice'

export interface ActionOption {
  value: string
  label: string
}

export interface ActionInput {
  /** Khóa thay vào body_template ở chỗ có chuỗi đúng bằng "{{name}}". */
  name: string
  kind: InputKind
  label: string
  required: boolean
  default: unknown
  /**
   * period_selection: chỉ các tiết engine cho phép (nút khóa thì liệt kê mọi tiết để xem). `default` là mảng period_id tường minh; luôn gửi, không để trống.
   * choice: các giá trị chọn được, chọn MỘT (vd loại nghỉ); `default` là `value` đang chọn hoặc null.
   */
  options: ActionOption[] | null
  /** date: ngày sớm nhất chọn được (YYYY-MM-DD). */
  min: string | null
  /** teacher_picker: chỉ hiện người thuộc cơ sở này (pack same_campus); null hoặc thiếu = không lọc. */
  campus_id?: string | null
  /** teacher_picker: chỉ hiện người có một vai trò (chính hoặc phụ) trong danh sách (approval.substitute_roles); thiếu = mọi vai trò. */
  substitute_roles?: string[] | null
}

export interface ActionConfirm {
  title: string
  /** Hậu quả bằng chữ, hiện trong hộp xác nhận. */
  consequence: string
  irreversible: boolean
}

export interface CardAction {
  id: string
  label: string
  kind: ActionKind
  method: 'POST' | 'PATCH' | 'DELETE'
  /** Đường dẫn đầy đủ, đã có /api/v1. */
  path: string
  /** Chỉ nút Hủy đơn: { "If-Match": "<version>" }. */
  headers: Record<string, string> | null
  /** Giá trị chuỗi "{{tên}}" được thay bằng input cùng tên; input tùy chọn để trống thì bỏ hẳn khóa. `version` đã nằm sẵn. */
  body_template: Record<string, unknown> | null
  inputs: ActionInput[]
  /** Có giá trị thì hiện hộp xác nhận trước khi gọi API. */
  confirm: ActionConfirm | null
  /** null = bấm được; có chữ = khóa và hiện lý do này. */
  disabled_reason: string | null
}

export interface Stamp {
  /** Ai làm gì lúc nào, vd "Trần Thị Bình đã duyệt đơn lúc 08:35 18/11". Kể cả khi người khác xử lý trước bạn. */
  text: string
  at: string | null
  actor_id: string | null
}

export interface Card {
  /** "<thread_id>/<type>". */
  id: string
  type: CardType
  thread_id: string
  case_id: string | null
  delegation_id: string | null
  /** version của ca lúc dựng thẻ; null với ủy quyền. 409 version_conflict thì tải lại luồng. */
  version: number | null
  title: string
  subtitle: string | null
  badge: Badge
  blocks: Block[]
  actions: CardAction[]
  stamp: Stamp | null
}

export type ThreadGroup = 'need_action' | 'waiting_others' | 'done'

/** Một dòng ở sidebar (GET /threads). */
export interface ThreadSummary {
  /** "case:<case_id>", "delegation:<delegation_id>"; thẻ nháp đơn trên stream mang "chat:<session_id>". */
  id: string
  case_id: string | null
  delegation_id: string | null
  title: string
  subtitle: string
  group: ThreadGroup
  unread: boolean
  updated_at: string // ISO 8601 UTC
  /** C-15: đơn nghỉ đột xuất; server đã xếp luồng cần làm đột xuất lên đầu nếu pack bật `pin_to_top`. */
  urgent?: boolean
}

/** GET /threads/{id}. */
export interface ThreadDetail {
  thread: ThreadSummary
  cards: Card[]
}

// ---------- sự kiện của POST /chat/stream (text/event-stream) ----------

export interface StreamMeta {
  session_id: string
}
export interface StreamStatus {
  /** Nhãn tiếng Việt của bước xử lý, không bao giờ có tên công cụ. */
  text: string
}
export interface StreamToken {
  text: string
}
export interface StreamCard {
  card: Card
}
export interface StreamInterrupt {
  session_id: string
  question: string
  /** Nhãn tiếng Việt của hành động cần xác nhận. */
  action: string
  /** POST đường dẫn này với { session_id, resume: "approve" | "reject" }. */
  resume_path: string
}
/** Đoạn quy chế Trợ lý đã tra; câu trả lời chỉ nhắc mã [id] có trong danh sách này (verifier đã lọc). */
export interface StreamCitation {
  id: string
  source: string
  title: string
  text: string
}
export interface StreamDone {
  session_id: string
  response: string
  citations: StreamCitation[]
}
export interface StreamError {
  code: string
  message: string
}

/**
 * Thứ tự: meta, các status, (tùy) card, rồi đúng một trong done | interrupt | error.
 * Sau interrupt hoặc error stream kết thúc, không có done.
 */
export type ChatStreamEvent =
  | { event: 'meta'; data: StreamMeta }
  | { event: 'status'; data: StreamStatus }
  | { event: 'token'; data: StreamToken }
  | { event: 'card'; data: StreamCard }
  | { event: 'interrupt'; data: StreamInterrupt }
  | { event: 'done'; data: StreamDone }
  | { event: 'error'; data: StreamError }
