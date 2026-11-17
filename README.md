# P-069 — Trợ lý điều phối vắng mặt & dạy thay cho trường THCS

Đội G18 / T069 · AI20K Build Phase Cohort 5 · Mentor: Nguyễn Thành Công

## Mô tả
Agent hỗ trợ quản lý vắng mặt và điều phối giáo viên dạy thay tại trường THCS: tiếp nhận đơn nghỉ → kiểm tra số dư và chính sách (có trích dẫn) → phân tích hệ quả → đề xuất người dạy thay → cảnh báo gián đoạn → người duyệt quyết định (HITL) → theo dõi sau duyệt. Mở rộng từ đề BO-07. Một lõi dùng chung, cấu hình bằng domain pack (YAML); pack doanh nghiệp tối thiểu chỉ là file cấu hình để nghiệm thu G1.

> **Dữ liệu:** toàn bộ dữ liệu demo/đánh giá là dữ liệu mẫu có nhãn (~60 ca: 40 Trường + 20 BO-07) cộng phỏng vấn quy trình; không phải dữ liệu thật của trường. Kết quả chưa phản ánh triển khai thực tế.

## Thành viên
| Họ tên | Vai trò | GitHub |
|---|---|---|
| Vũ Văn Trường | Team Lead, M1: lõi backend (duyệt đa cấp, audit, RBAC) | Sz3RO |
| Vũ Xuân Trường | M2: AI layer (intake, Policy RAG, citation verifier, eval) | |
| Lê Huy Anh | M3: Pack Trường (S-01..S-04, S-06, S-08 mức P1), UI giáo vụ | |
| Nguyễn Tấn Dũng | M4: Compute tools, dữ liệu eval, màn hình HITL, deploy/CI | |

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
- Wireframe / UI Flow: [docs/ui-flow.md](docs/ui-flow.md)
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
