# Schema cấu hình domain pack (YAML)

**Mã việc:** T-003, XD-01   **Trạng thái:** DRAFT, chờ cả nhóm review

> **Quy trình v2.** Khối `approval` dưới đây theo Quy trình v2 (ý kiến thành viên nhóm, đã xác nhận, **chưa kiểm chứng với trường**): một bước duyệt theo cơ sở, ủy quyền cho BGH, không còn cấp 2, ngưỡng số ngày và vai trò giáo vụ. Khớp `DEFAULT_PACK` và bộ đọc `from_pack` trong `src/core/approval_config.py`; khi file này và code khác nhau thì theo code.

Một lõi dùng chung, mỗi miền là một file YAML. Đổi quy chế không được sửa code lõi (US-005, K9: cấu hình pack Trường < 2 ngày công). Pack doanh nghiệp tối thiểu (BO-07 gốc) chỉ là một file cấu hình khác, không có code riêng (US-008).

## Cấu trúc

```yaml
# packs/truong-thcs.yaml  (ví dụ, giá trị là dữ liệu mẫu; file thật nằm trong repo)
pack_id: truong_thcs
version: 1
name: "Trường THCS (mẫu)"
locale: vi-VN

roles:                      # tên vai trò hiển thị -> role trong hệ thống (chuỗi tự do, không enum)
  teacher: "Giáo viên"
  dept_head: "Tổ trưởng chuyên môn"
  bgh: "Thành viên Ban Giám hiệu"
  principal: "Hiệu trưởng"
  admin: "Điều phối viên"

leave_types:
  - code: annual
    name: "Nghỉ phép năm"
    yearly_quota_days: 12
    needs_attachment: false
  - code: sick
    name: "Nghỉ ốm"
    yearly_quota_days: 30
    needs_attachment: true
  - code: personal
    name: "Nghỉ việc riêng"
    yearly_quota_days: 3
    needs_attachment: false

approval:                            # Quy trình v2: MỘT bước duyệt, định tuyến theo cơ sở của người tạo đơn
  approver_role: principal           # duyệt đơn của mọi cơ sở trong tenant
  allow_delegation: true             # cho phép hiệu trưởng ủy quyền (bảng delegations)
  delegate_role: bgh                 # vai trò được ủy quyền duyệt theo cơ sở; đơn của chính vai trò này chỉ approver_role duyệt
  route_by: campus                   # chỉ hỗ trợ "campus"; KHÔNG định tuyến theo số ngày hay loại nghỉ
  requester_roles: [teacher, dept_head, bgh]   # ai tạo/gửi đơn được; approver_role xin nghỉ ngoài hệ thống
  coordinator_roles: [dept_head, principal, bgh]  # bố trí người thay, xử lý xin miễn, xếp dạy bù
  substitute_roles: [teacher, dept_head]       # ai được bố trí dạy thay
  urgent:                            # C-15: chỉ là cờ ưu tiên, KHÔNG đổi luồng (không còn skip_levels)
    notify_priority: high            # dành cho thông báo in-app (chưa làm)

substitute:                          # S-02..S-04 (chỉ pack Trường)
  top_n: 3
  hard_constraints:                  # lọc TRƯỚC: vi phạm = loại, 0% cho phép (đề xuất thêm: đúng chuyên môn; chốt sau phỏng vấn)
    - no_timetable_conflict
    - max_periods_per_day: 5
    - max_periods_per_week: 18
  soft_preferences:                  # chỉ để xếp thứ tự SAU khi lọc; KHÔNG có điểm số: so sánh lần lượt theo thứ tự này; thứ tự tạm, chờ trường xác nhận; hệ thống chỉ gợi ý, không tự phân công
    - same_subject                   # engine hiểu: same_subject, balance_workload, same_department, class_continuity, knows_class
    - balance_workload
    - same_department
    - class_continuity
  rank_candidates: true              # false = chỉ lọc điều kiện cứng, ghi rõ "chưa xếp hạng"
  warn_on_exam: true                 # cảnh báo nếu rơi tiết hoặc tuần kiểm tra
  response_timeout_hours: 24         # S-06: nhắc người thay; người thay không từ chối tùy ý nên không còn chuyển người kế tiếp (chưa làm)

holidays:                            # dùng khi đếm ngày làm việc
  source: data/holidays_2026.csv

policy_corpus:                       # văn bản đưa vào RAG
  - doc_id: blld_2019
    title: "Bộ luật Lao động 2019"
    path: data/policies/blld_2019.md
    effective_from: "2021-01-01"

notifications:
  channel: in_app                    # không email, không Zalo
```

## Quy tắc
- **Chỉ khai báo, không có logic.** Logic (tính số dư, kiểm tra trùng lịch, định tuyến) nằm trong code lõi và đọc giá trị từ YAML.
- **Kiểm tra khi nạp.** Pack Loader dùng Pydantic để xác thực. Thiếu trường bắt buộc hoặc kiểu sai thì từ chối khởi động và nêu rõ dòng lỗi.
- **Đánh số phiên bản.** Mỗi lần đổi tăng `version`; `AuditLog` ghi `pack_version` đang dùng.
- **Pack doanh nghiệp:** bỏ khối `substitute` và các khóa bố trí người thay (`coordinator_roles`, `substitute_roles`); chỉ giữ `leave_types`, `approval` (`approver_role`, `delegate_role`, `route_by`), `holidays`, `policy_corpus`.

## Pack Loader (`src/packs/`)
- `load_pack(path)` đọc YAML bằng `yaml.safe_load`, kiểm tra bằng model Pydantic v2 (`strict`, `extra="forbid"`: sai kiểu hoặc gõ sai tên khóa là lỗi, không tự ép kiểu hay bỏ qua), rồi trả `Pack` bất biến. Lỗi ném `PackError` nêu file và đường dẫn khóa, ví dụ `substitute.hard_constraints.max_periods_per_day: phải >= 1 (nhận -3)`.
- **Bất biến nông:** `Pack` là `frozen` (không gán lại trường được) nhưng `dict`/`list` bên trong vẫn sửa được tại chỗ; không sửa pack sau khi nạp (đối tượng từ `get_pack()` dùng chung). Đổi cấu hình thì sửa YAML rồi `reload_pack()`.
- **An toàn `PACK_PATH`:** biến này do bên deploy kiểm soát, không phải input của người dùng cuối. Ở production chỉ trỏ tới file trong `packs/`, không trỏ ra ngoài (loader dùng `yaml.safe_load` nên không thực thi mã; thông báo lỗi có thể in lại giá trị sai nên không nên trỏ vào file nhạy cảm).
- `get_pack()` trả pack đang dùng, nạp một lần rồi cache; chọn file bằng biến môi trường `PACK_PATH` (mặc định `packs/truong-thcs.yaml`, đường dẫn tương đối tính từ thư mục gốc repo). `reload_pack()` bỏ cache.
- Pack có sẵn: `packs/truong-thcs.yaml` (Trường THCS) và `packs/bo07.yaml` (doanh nghiệp tối thiểu, duyệt một bước, không có khối `substitute`).
- Kiểm tra chéo khi nạp: mọi vai trò được nhắc phải có trong `roles`; `approver_role` không nằm trong `requester_roles`; `delegate_role` khác `approver_role` và bắt buộc khi `allow_delegation`; có khối `substitute` thì phải có `coordinator_roles` và `substitute_roles`, không có thì hai khóa này phải trống; `max_periods_per_day` không lớn hơn `max_periods_per_week`.
- Tham số thêm, đều có mặc định và đang **chờ phỏng vấn**: `approval.principal_scope` (chỉ `tenant`, PRD #9), `substitute.max_exemption_requests` (mặc định 1; bỏ trống = không giới hạn, PRD #10), `substitute.hard_constraints.require_same_subject` (mặc định false), `substitute.rank_candidates` (mặc định true; false = chỉ lọc cứng, ghi "chưa xếp hạng"). `max_periods_per_day`, `max_periods_per_week` và `response_timeout_hours` vẫn là giá trị mẫu.
- Chưa nối vào engine duyệt và router: code đang đọc `DEFAULT_PACK` trong `src/core/approval_config.py`. Khi nối, `from_pack(get_pack().model_dump())` cho đúng cấu hình của pack Trường; pack doanh nghiệp (không có `coordinator_roles`) cần `from_pack` chấp nhận danh sách trống.

## Khóa của khối `approval` (code đọc)
| Khóa | Kiểu | Mặc định | Ý nghĩa |
|---|---|---|---|
| `approver_role` | chuỗi, bắt buộc | `principal` | Vai trò duyệt đơn của mọi cơ sở; cũng là vai trò xem cả trường và tự xử lý mọi đơn |
| `allow_delegation` | bool | `true` | Cho phép ủy quyền duyệt (và điều phối) cho `delegate_role` theo cơ sở |
| `delegate_role` | chuỗi | `bgh` | Vai trò được ủy quyền; phải khác `approver_role`. Có ủy quyền hiệu lực cho cơ sở của đơn thì duyệt và điều phối được đơn đó (trừ duyệt đơn của chính vai trò này) |
| `route_by` | `campus` | `campus` | Duyệt định tuyến theo `Case.campus_id` (cơ sở của người tạo) |
| `requester_roles` | danh sách chuỗi | `[teacher, dept_head, bgh]` | Ai tạo/gửi đơn; vai trò ngoài danh sách (hiệu trưởng) nhận `403` |
| `coordinator_roles` | danh sách chuỗi | `[dept_head, principal, bgh]` | Bố trí người thay, xử lý xin miễn, xếp dạy bù. Phạm vi suy từ vai trò: `approver_role` là cả trường, `delegate_role` theo cơ sở được ủy quyền, vai trò còn lại (tổ trưởng) theo tổ (`department`) của người xin nghỉ |
| `substitute_roles` | danh sách chuỗi | `[teacher, dept_head]` | Ai được bố trí dạy thay |
| `urgent.notify_priority` | chuỗi | (không dùng) | Ưu tiên thông báo cho đơn `urgent`; chưa làm |

## Khóa đã bỏ và khóa trung gian
Bộ đọc cấu hình **từ chối** (ném lỗi nêu rõ lý do) ba khóa cũ, để pack cũ không chạy sai âm thầm:
- `approval.levels` (kể cả `level`, `role`, `required_if_days_over`, `scope`): Quy trình v2 chỉ có một bước duyệt, không còn cấp 2 hay ngưỡng số ngày. (`scope: tenant|department` từng được thêm ở phiên bản trung gian của code để tổ trưởng chỉ thấy đơn cùng tổ; nay phạm vi xem suy ra từ `coordinator_roles`.)
- `approval.assigner_role` (giáo vụ chốt người thay): thay bằng `coordinator_roles`.
- `approval.substitute_role` (một vai trò): thay bằng `substitute_roles`.
- Vai trò `registrar` (giáo vụ) không còn trong luồng; tên vai trò vẫn là chuỗi nên có thể giữ nếu cần tương thích.

Các khóa `approval.urgent.enabled`, `same_day_cutoff` và `skip_levels` của bản cũ **không bị từ chối nhưng không còn được đọc**: nghỉ đột xuất chỉ là cờ `urgent` trên đơn, không đổi luồng (bộ đọc hiện bỏ qua cả khối `urgent`).

## Việc chưa chốt
- Thư mục `packs/` đã có (`truong-thcs.yaml`, `bo07.yaml`). Thư mục `data/` (ngày lễ, văn bản chính sách) chưa có file; Pack Loader chưa kiểm tra file đó tồn tại.
- `max_periods_per_day` và `max_periods_per_week` là giá trị mẫu, cần lấy từ phỏng vấn.
- Quy trình v2 chưa kiểm chứng với trường: tên vai trò, một bước duyệt, ủy quyền theo cơ sở. Hiệu trưởng cấp trường hay theo cơ sở chưa chốt (khối `approval` hiện giả định cấp trường).
