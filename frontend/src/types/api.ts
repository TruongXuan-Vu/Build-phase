// Kiểu dữ liệu theo schema THẬT của backend (src/api/auth.py, src/api/cases.py trên nhánh feature/case-fsm)
// và docs/api-contract.md. Tên vai trò là chuỗi tự do (chưa chốt), không dùng enum.

export type Role = string

export interface User {
  id: string
  tenant_id: string
  email: string
  name: string
  role: Role
  teacher_id: string | null
  /** Tổ chuyên môn; tổ trưởng chỉ thấy đơn cùng tổ. null với vai trò không thuộc tổ. */
  department: string | null
}

export interface LoginRequest {
  email: string
  password: string
}

export interface LoginResponse {
  access_token: string
  user: User
}

/** Trạng thái của ca (docs/ontology.md §2). Chuỗi, không enum: backend có thể thêm trạng thái mới. */
export type CaseState = string

export interface Case {
  id: string
  tenant_id: string
  requester_id: string
  leave_type: string
  date_from: string // YYYY-MM-DD
  date_to: string
  working_days: number
  reason: string
  urgent: boolean
  state: CaseState
  /** Khóa lạc quan: mọi thao tác ghi phải gửi kèm, lệch thì 409 version_conflict. */
  version: number
  created_at: string // ISO 8601
}

export type DecisionAction = 'approve' | 'reject' | 'request_changes'

export interface ApprovalStep {
  level: number
  approver_id: string
  decision: DecisionAction
  note: string | null
  decided_at: string
}

export type SubstituteStatus = 'proposed' | 'accepted' | 'declined' | 'expired'

export interface SubstituteProposal {
  id: string
  case_id: string
  /** User.id của giáo viên được đề nghị dạy thay. */
  teacher_id: string
  rank: number
  reason: string | null
  violations: unknown[]
  status: SubstituteStatus
  created_at: string
}

export interface CaseDetail extends Case {
  approval_steps: ApprovalStep[]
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

export interface AssignmentRequest {
  teacher_id: string
  version: number
}

export interface SubstituteResponseRequest {
  action: 'accept' | 'decline'
  version: number
}

export interface AuditEntry {
  id: number
  action: string
  actor_id: string | null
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
