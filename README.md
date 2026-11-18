# P-069 — Trợ lý điều phối vắng mặt & dạy thay cho trường THCS

Đội G18 / T069 · AI20K Build Phase Cohort 5 · Mentor: Nguyễn Thành Công

## Mô tả
Agent hỗ trợ quản lý vắng mặt và điều phối giáo viên dạy thay tại trường THCS: tiếp nhận đơn nghỉ → kiểm tra số dư và chính sách (có trích dẫn) → phân tích hệ quả → người duyệt quyết định (HITL) → tổ trưởng bố trí người dạy thay hoặc dạy bù (hệ thống chỉ gợi ý, cảnh báo gián đoạn) → theo dõi sau duyệt. Mở rộng từ đề BO-07. Một lõi dùng chung, cấu hình bằng domain pack (YAML); pack doanh nghiệp tối thiểu chỉ là file cấu hình để nghiệm thu G1.

**Quy trình duyệt (Quy trình v2, ý kiến thành viên nhóm, đã xác nhận, chưa kiểm chứng với trường):** duyệt MỘT bước theo cơ sở của người tạo đơn, do hiệu trưởng hoặc thành viên BGH được hiệu trưởng ủy quyền cho cơ sở đó (một người duyệt là đủ). Giáo viên, tổ trưởng và BGH đều tạo đơn; đơn của BGH chỉ hiệu trưởng duyệt; chỉ hiệu trưởng xin nghỉ ngoài hệ thống. Tổ trưởng không duyệt, mà sau khi đơn được duyệt thì bố trí người dạy thay hoặc dạy bù (cùng hiệu trưởng và BGH được ủy quyền). Người dạy thay không từ chối tùy ý: báo hoàn thành, hoặc xin miễn kèm lý do. Không còn vai trò giáo vụ. Chi tiết: `docs/ontology.md`, `docs/api-contract.md` (đã có trên `develop`).

> **Dữ liệu:** toàn bộ dữ liệu demo/đánh giá là dữ liệu mẫu có nhãn (~60 ca: 40 Trường + 20 BO-07) cộng phỏng vấn quy trình; không phải dữ liệu thật của trường. Kết quả chưa phản ánh triển khai thực tế.

## Thành viên
| Họ tên | Vai trò | GitHub |
|---|---|---|
| Vũ Văn Trường | Team Lead, M1: lõi backend (duyệt một bước theo cơ sở + ủy quyền BGH, bố trí/xin miễn/dạy bù theo tiết, audit, RBAC), API cho khung Trợ lý (danh sách luồng + schema thẻ, nhật ký toàn trường, người dùng/cơ sở), nền frontend (API client, đăng nhập, phân quyền trang, mock), màn đăng nhập/403 và khung Nhật ký | Sz3RO |
| Vũ Xuân Trường | M2: AI layer (intake, Policy RAG, citation verifier, eval), khung Trợ lý dùng chung (sidebar luồng, ô nhắn, trạng thái chạy/LLM lỗi/rỗng) và luồng tạo đơn (S1) | |
| Lê Huy Anh | M3: Pack Trường (S-01..S-04, S-06, S-08 mức P1), thẻ điều phối theo tiết (phương án trọn ca, lập lại phương án), thẻ người thay (điện thoại), thẻ ủy quyền | |
| Nguyễn Tấn Dũng | M4: Compute tools, dữ liệu eval, bộ hiển thị thẻ và thanh hành động HITL dùng chung, thẻ "Đơn chờ duyệt", panel xem đối tượng, màn Nhật ký, deploy/CI | |

Phân công chi tiết: [docs/phan-cong.md](docs/phan-cong.md)

## Tech stack
Python 3.12 · FastAPI · LangGraph · React + Vite + Tailwind · PostgreSQL (Supabase + pgvector) · embedding cục bộ `intfloat/multilingual-e5-small` (384 chiều) · Redis · Langfuse

> Python 3.12 là phiên bản đích; CI của template hiện chạy 3.11 và sẽ được cập nhật trong một PR riêng.

## Quick start

### Backend
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # điền API key; KHÔNG commit .env
make run
```
Swagger UI: http://localhost:8000/docs

### Frontend
```bash
cd frontend
npm install
cp .env.example .env      # VITE_API_URL trỏ tới backend (mặc định http://localhost:8000)
npm run dev
```
Mở http://localhost:3000 (cổng này khớp `CORS_ORIGINS` mặc định của backend). Chi tiết: [frontend/README.md](frontend/README.md)

### Docker Compose
```bash
docker compose up -d
```

### Test và lint
```bash
make test
make lint
python eval/run_eval.py
```

## Tài liệu
- Brief (1 trang): [docs/brief.md](docs/brief.md)
- PRD: [docs/prd.md](docs/prd.md)
- Wireframe / UI Flow (khung "Trợ lý": luồng, thẻ, panel): [docs/ui-flow.md](docs/ui-flow.md)
- Kiến trúc: [docs/architecture_diagram.md](docs/architecture_diagram.md)
- Ontology: [docs/ontology.md](docs/ontology.md)
- API contract: [docs/api-contract.md](docs/api-contract.md)
- Schema pack YAML: [docs/pack-schema.md](docs/pack-schema.md)
- Phân công: [docs/phan-cong.md](docs/phan-cong.md)

## Quy trình làm việc
- Nhánh: `main` luôn deploy được, không push trực tiếp. Tích hợp qua `develop`; mỗi việc một `feature/<tên>`.
- Commit: `type(scope): mô tả` (`feat`, `fix`, `docs`, `test`, `refactor`, `chore`).
- Mỗi PR cần ≥ 1 người khác review và CI (ruff + pytest) xanh.
- Hook AI log đã có sẵn trong repo; không tắt, không dùng `--no-verify`.

## Liên kết
- Repo: https://github.com/AI20K-Build-Phase-Cohort-5/P-069
- Live URL: chưa deploy (dự kiến Render + Vercel)
