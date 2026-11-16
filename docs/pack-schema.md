# Schema cấu hình domain pack (YAML)

**Mã việc:** T-003, XD-01   **Trạng thái:** DRAFT, chờ cả nhóm review

Một lõi dùng chung, mỗi miền là một file YAML. Đổi quy chế không được sửa code lõi (US-005, K9: cấu hình pack Trường < 2 ngày công). Pack doanh nghiệp tối thiểu (BO-07 gốc) chỉ là một file cấu hình khác, không có code riêng (US-008).

## Cấu trúc

```yaml
# packs/truong_thcs.yaml  (ví dụ, giá trị là dữ liệu mẫu)
pack_id: truong_thcs
version: 1
name: "Trường THCS (mẫu)"
locale: vi-VN

roles:                      # tên vai trò hiển thị -> role trong hệ thống
  teacher: "Giáo viên"
  registrar: "Giáo vụ"
  dept_head: "Tổ trưởng chuyên môn"
  principal: "Hiệu trưởng"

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

approval:
  levels:
    - level: 1
      role: dept_head
    - level: 2
      role: principal
      required_if_days_over: 3       # vượt ngưỡng số ngày thì cần cấp 2
  urgent:                            # C-15: cấu hình, không phải luồng code riêng
    enabled: true
    same_day_cutoff: "07:00"         # báo nghỉ sau giờ này tính là đột xuất
    skip_levels: [2]                 # bỏ cấp 2, giữ cấp 1
    notify_priority: high

substitute:                          # S-02..S-04 (chỉ pack Trường)
  top_n: 3
  hard_constraints:                  # vi phạm = loại, 0% cho phép
    - no_timetable_conflict
    - max_periods_per_day: 5
    - max_periods_per_week: 18
  soft_preferences:                  # chỉ để xếp hạng
    - same_department
    - same_subject
    - balance_workload
  warn_on_exam: true                 # cảnh báo nếu rơi tiết hoặc tuần kiểm tra
  response_timeout_hours: 24         # S-06: nhắc và chuyển người kế tiếp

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
- **Pack doanh nghiệp:** bỏ khối `substitute` và vai trò `registrar`; chỉ giữ `leave_types`, `approval` (2 cấp), `holidays`, `policy_corpus`.

## Việc chưa chốt
- Tên và đường dẫn thư mục `packs/`, `data/` (đề xuất như trên).
- Ngưỡng `required_if_days_over`, `max_periods_per_day` và `max_periods_per_week` là giá trị mẫu, cần lấy từ phỏng vấn giáo vụ.
