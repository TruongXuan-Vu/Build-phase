// Kiểu dữ liệu theo schema THẬT của backend (src/api/*.py trên nhánh feature/case-fsm, Quy trình v2) và
// docs/api-contract.md (nhánh docs/t003-process-v2). Quy trình v2 là ý kiến thành viên nhóm, chưa kiểm chứng với trường.
// Tên vai trò và trạng thái vẫn là CHUỖI TỰ DO (chưa chốt, backend đọc từ cấu hình), không dùng enum:
// các union "Known*" chỉ để gợi ý khi gõ code, `(string & {})` giữ cho giá trị lạ vẫn hợp lệ.

/** Vai trò đã biết ở Quy trình v2. `registrar` (giáo vụ) không còn trong luồng. */
export type KnownRole = 'teacher' | 'dept_head' | 'bgh' | 'principal' | 'admin'
export type Role = KnownRole | (string & {})

/** Một vai trò của người dùng kèm tên hiển thị lấy từ pack (T-046). */
export interface RoleOption {
  role: Role
  label: string
}

export interface User {
  id: string
  tenant_id: string
  email: string
  name: string
  /** Vai trò ĐANG DÙNG trong phiên (token mang một vai trò). */
  role: Role
  /** Mọi vai trò của người này, vai trò chính trước. Thiếu (backend cũ, test cũ) = chỉ có `role`. */
  roles?: RoleOption[]
  teacher_id: string | null
  /** Tổ chuyên môn; tổ trưởng bố trí người thay cho đơn cùng tổ. null với vai trò không thuộc tổ. */
  department: string | null
  /** Cơ sở làm việc; đơn của người này mang campus_id này. null với hiệu trưởng (cấp trường). */
  campus_id: string | null
}

export interface LoginRequest {
  email: string
  password: string
}

export interface LoginResponse {
  access_token: string
  user: User
}

/** Trạng thái của ca (docs/ontology.md §2, Quy trình v2). */
export type KnownCaseState =
  | 'draft'
  | 'submitted' // chỉ cho đường quay về về sau, chưa dùng
  | 'changes_requested'
  | 'awaiting_approval' // một bước duyệt: hiệu trưởng hoặc BGH được ủy quyền cho cơ sở
  | 'awaiting_substitute' // đã duyệt, chờ bố trí người thay
  | 'substitute_assigned' // đã bố trí, chờ người thay báo hoàn thành hoặc xin miễn
  | 'exemption_requested' // người thay xin miễn/đổi, chờ người điều phối xử lý
  | 'makeup_pending' // chờ dạy bù
  | 'completed'
  | 'rejected'
  | 'cancelled'
export type CaseState = KnownCaseState | (string & {})

export interface Case {
  id: string
  tenant_id: string
  requester_id: string
  /** Cơ sở của người tạo lúc tạo đơn; quyết định ai duyệt được. null nếu người tạo không có cơ sở. */
  campus_id: string | null
  leave_type: string
  date_from: string // YYYY-MM-DD
  date_to: string
  /** Chỉ để hiển thị (T2-T6, chưa trừ ngày lễ); KHÔNG dùng để định tuyến duyệt. */
  working_days: number
  reason: string
  /** Cờ ưu tiên; không đổi luồng duyệt. */
  urgent: boolean
  state: CaseState
  /** Khóa lạc quan: mọi thao tác ghi phải gửi kèm, lệch thì 409 version_conflict. */
  version: number
  created_at: string // ISO 8601
}

export type DecisionAction = 'approve' | 'reject' | 'request_changes'

export interface ApprovalStep {
  /** Luôn 1: chỉ còn một bước duyệt. */
  level: number
  /** Khi duyệt theo ủy quyền, đây là BGH; hiệu trưởng ủy quyền nằm trong audit (`acting_for`). */
  approver_id: string
  decision: DecisionAction
  note: string | null
  decided_at: string
}

/** Một lần bố trí người dạy thay. Người thay không được từ chối tùy ý: chỉ báo hoàn thành hoặc xin miễn. */
export type SubstituteStatus = 'assigned' | 'exemption_requested' | 'done' | 'released'

export interface SubstituteProposal {
  id: string
  case_id: string
  /** Tiết được bố trí; null ở dữ liệu cũ (từ trước khi bố trí theo tiết). */
  case_period_id: string | null
  /** User.id của người được bố trí dạy thay. */
  teacher_id: string
  rank: number
  reason: string | null
  violations: unknown[]
  status: SubstituteStatus
  /** Lý do xin miễn của người thay (khi status = exemption_requested). */
  exemption_reason: string | null
  created_at: string
}

/**
 * Trạng thái một tiết (bố trí theo từng tiết): open -> assigned | makeup; assigned -> done | exemption_requested;
 * exemption_requested -> assigned | makeup; makeup -> done. Trạng thái ca tổng hợp từ các tiết.
 */
export type PeriodStatus = 'open' | 'assigned' | 'exemption_requested' | 'makeup' | 'done'

/**
 * Một tiết cần dạy thay của ca, sinh khi ca được duyệt từ thời khóa biểu của người nghỉ. Người nghỉ không có thời khóa
 * biểu thì ca có MỘT tiết đại diện (slot_id, period, class_id, subject đều null).
 */
export interface CasePeriod {
  id: string
  case_id: string
  date: string // YYYY-MM-DD
  slot_id: string | null
  class_id: string | null
  subject: string | null
  /** Tiết thứ mấy trong ngày; null ở tiết đại diện. */
  period: number | null
  status: PeriodStatus
  /** Ngày dạy bù (khi status = makeup), có thể null nếu chưa chọn ngày. */
  makeup_date: string | null
  /** Người thay hiện tại (User.id); null nếu chưa bố trí hoặc dạy bù. */
  teacher_id: string | null
  proposal_id: string | null
  /** Lý do xin miễn (khi status = exemption_requested); null với người xin nghỉ (không được xem). */
  exemption_reason: string | null
  /**
   * Số lần xin miễn còn lại trong ca của người gọi: chỉ có ở tiết đang do chính người gọi dạy (assigned hoặc
   * exemption_requested) và khi cấu hình có giới hạn; null ở mọi trường hợp khác. Bằng 0 thì ẩn nút xin miễn.
   */
  exemptions_left: number | null
}

export interface CaseDetail extends Case {
  approval_steps: ApprovalStep[]
  /** Các tiết cần dạy thay; rỗng khi ca chưa được duyệt. */
  periods: CasePeriod[]
  substitutes: SubstituteProposal[]
  /** Chưa có ở backend: luôn null. */
  impact: Record<string, unknown> | null
  /** Chưa có ở backend: luôn []. */
  citations: unknown[]
}

export interface CaseCreate {
  leave_type: string
  date_from: string
  date_to: string
  reason: string
  urgent?: boolean
}

export type CasePatch = Partial<CaseCreate>

export interface DecisionRequest {
  action: DecisionAction
  note?: string | null
  version: number
}

/** Một mục bố trí: có teacher_id thì bố trí người thay cho tiết; không có thì xếp tiết đó dạy bù. */
export interface AssignmentItem {
  period_id: string
  teacher_id?: string
  /** Chỉ khi xếp dạy bù (không có teacher_id). */
  makeup_date?: string | null
  note?: string | null
}

/**
 * Bố trí THEO TỪNG TIẾT (assignments, bố trí một phần được) hoặc dạng cũ (teacher_id: một người cho mọi tiết đang open).
 * Chỉ dùng MỘT trong hai.
 */
export interface AssignmentRequest {
  version: number
  teacher_id?: string
  assignments?: AssignmentItem[]
}

export interface VersionRequest {
  version: number
}

/** Hành động trên các tiết của người gọi: bỏ trống period_ids = mọi tiết hợp lệ. */
export interface PeriodsRequest {
  version: number
  period_ids?: string[]
}

/**
 * Báo hoàn thành: người thay chỉ báo được tiết có ngày <= hôm nay. Người điều phối xác nhận tiết dạy bù phải có
 * makeup_date (gửi kèm hoặc đã có sẵn), không sớm hơn ngày của tiết gốc.
 */
export interface ReportDoneRequest extends PeriodsRequest {
  makeup_date?: string | null // YYYY-MM-DD
}

/** Người thay gửi lý do chính đáng để xin miễn/đổi (các tiết được bố trí cho mình). */
export interface ExemptionRequest extends PeriodsRequest {
  reason: string
}

/** Cách xử lý xin miễn: giữ phân công, chọn giáo viên khác (kèm teacher_id), hoặc xếp lịch dạy bù. */
export type ExemptionOption = 'keep' | 'replace' | 'makeup'

export interface ResolveExemptionRequest extends PeriodsRequest {
  option: ExemptionOption
  /** Bắt buộc khi option = replace; phải khác người hiện được bố trí và không trùng lịch. */
  teacher_id?: string | null
  note?: string | null
  /** Tùy chọn khi option = makeup. */
  makeup_date?: string | null
}

/** Không tìm được người thay: chuyển mọi tiết đang open sang dạy bù. */
export interface MakeupRequest {
  note?: string | null
  makeup_date?: string | null // YYYY-MM-DD
  version: number
}

/** Ủy quyền duyệt: hiệu trưởng ủy cho một thành viên BGH theo cơ sở, trong khoảng ngày. */
export interface Delegation {
  id: string
  tenant_id: string
  principal_id: string
  delegate_id: string
  campus_id: string
  valid_from: string // YYYY-MM-DD
  valid_to: string
  /** Có giá trị khi đã thu hồi (không xóa dòng). */
  revoked_at: string | null
  /** Đang hiệu lực hôm nay: chưa thu hồi và nằm trong khoảng ngày. */
  active: boolean
}

export interface DelegationCreate {
  delegate_id: string
  campus_id: string
  valid_from: string
  valid_to: string
}

export interface AuditEntry {
  id: number
  action: string
  actor_id: string | null
  /** Có `acting_for` (id hiệu trưởng) khi hành động được thực hiện theo ủy quyền. */
  tool_result: Record<string, unknown> | null
  pack_version: number | null
  at: string
}

export interface CaseListParams {
  state?: CaseState
  from?: string
  to?: string
}

/** Định dạng lỗi chuẩn của backend: {"error": {"code", "message", "fields?"}}. */
export interface ApiErrorBody {
  error: { code: string; message: string; fields?: string[] }
}

// ---------- danh bạ và nhật ký toàn trường (T-044, T-045) ----------

export interface Campus {
  id: string
  name: string
}

/** GET /users: không có email; `roles` gồm cả vai trò phụ. */
export interface DirectoryUser {
  id: string
  name: string
  role: Role
  roles: Role[]
  role_labels: string[]
  department: string | null
  campus_id: string | null
  campus_name: string | null
}

export interface DirectoryQuery {
  role?: string
  q?: string
  campus_id?: string
  department?: string
  limit?: number
}

/** Một dòng của GET /audit (mới nhất trước). */
export interface AuditFeedEntry {
  id: number
  at: string // ISO 8601 UTC
  action: string
  /** Nhãn tiếng Việt của hành động; mã lạ thì "Thao tác khác". */
  action_label: string
  actor_id: string | null
  actor_name: string | null
  case_id: string | null
  requester_name: string | null
  /** Chi tiết (from/to, ghi chú, acting_for...). */
  tool_result: Record<string, unknown> | null
}

export interface AuditFeedPage {
  items: AuditFeedEntry[]
  /** Gửi lại làm `before_id` để lấy trang cũ hơn; null = hết. */
  next_before_id: number | null
}

export interface AuditFeedQuery {
  case_id?: string
  actor_id?: string
  /** Tiền tố mã hành động, vd "case.decision". */
  action?: string
  from?: string // YYYY-MM-DD giờ Việt Nam
  to?: string
  q?: string
  before_id?: number
  limit?: number
}
