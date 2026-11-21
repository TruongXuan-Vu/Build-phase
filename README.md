# P-069 — Trợ lý điều phối vắng mặt & dạy thay cho trường THCS

Đội G18 / T069 · AI20K Build Phase Cohort 5 · Mentor: Nguyễn Thành Công

## Mô tả
Agent hỗ trợ quản lý vắng mặt và điều phối giáo viên dạy thay tại trường THCS: tiếp nhận đơn nghỉ → kiểm tra số dư và chính sách (có trích dẫn) → phân tích hệ quả → người duyệt quyết định (HITL) → tổ trưởng bố trí người dạy thay hoặc dạy bù (hệ thống chỉ gợi ý, cảnh báo gián đoạn) → theo dõi sau duyệt. Mở rộng từ đề BO-07. Một lõi dùng chung, cấu hình bằng domain pack (YAML); pack doanh nghiệp tối thiểu chỉ là file cấu hình để nghiệm thu G1.

**Quy trình (đã xác nhận với trường, phỏng vấn 18/11/2026):** BGH duyệt đơn, MỘT bước theo cơ sở của đơn: hiệu trưởng, hoặc thành viên BGH được hiệu trưởng ủy quyền cho cơ sở đó. Giáo viên, tổ trưởng và BGH đều tạo đơn; đơn của người có vai trò BGH chỉ hiệu trưởng duyệt; hiệu trưởng xin nghỉ ngoài hệ thống. **Tổ trưởng sắp xếp người dạy thay và không duyệt đơn**; hiệu trưởng và BGH được ủy quyền chỉ điều phối dự phòng. Không giới hạn số tiết dạy thay; gợi ý người thay tất định, cùng chuyên môn, cùng cơ sở, ưu tiên người dạy thay ít hơn. Người dạy thay không từ chối tùy ý: báo hoàn thành, hoặc xin miễn kèm lý do. Chi tiết: [docs/ontology.md](docs/ontology.md), [docs/api-contract.md](docs/api-contract.md).

**Giao diện:** một khung "Trợ lý" duy nhất: thanh bên là các luồng việc, giữa là hội thoại và thẻ có nút HITL. Trợ lý chỉ đọc và soạn nháp; mọi thao tác ghi (gửi đơn, duyệt, bố trí, ủy quyền) chỉ xảy ra khi người có quyền bấm nút trên thẻ. Không có LLM (chưa có key hoặc provider lỗi) thì Trợ lý chạy luật offline, thẻ và nút vẫn dùng đủ. Chi tiết: [docs/ui-flow.md](docs/ui-flow.md), [docs/card-schema.md](docs/card-schema.md).

> **Dữ liệu:** dữ liệu demo là dữ liệu mẫu có nhãn. Eval có 124 ca có nhãn (engine Trường, quy tắc và trích dẫn, quy chế, Trợ lý Trường, BO-07) cộng một bộ chạy trên thời khóa biểu thật đã ẩn danh, chỉ lưu ở `data/` trên máy (gitignore). Kết quả chưa phản ánh triển khai thực tế.

## Thành viên
| Họ tên | Vai trò | GitHub |
|---|---|---|
| Vũ Văn Trường | Team Lead, M1: lõi backend (duyệt một bước theo cơ sở + ủy quyền BGH, bố trí/xin miễn/dạy bù theo tiết, audit, RBAC), API cho khung Trợ lý (danh sách luồng + schema thẻ, nhật ký toàn trường, người dùng/cơ sở), nền frontend (API client, đăng nhập, phân quyền trang, mock), màn đăng nhập/403 và khung Nhật ký | Sz3RO |
| Vũ Xuân Trường | M2: AI layer (intake, Policy RAG, citation verifier, eval), khung Trợ lý dùng chung (sidebar luồng, ô nhắn, trạng thái chạy/LLM lỗi/rỗng) và luồng tạo đơn (S1) | |
| Lê Huy Anh | M3: Pack Trường (S-01..S-04, S-06, S-08 mức P1), thẻ điều phối theo tiết (phương án trọn ca, lập lại phương án), thẻ người thay (điện thoại), thẻ ủy quyền | |
| Nguyễn Tấn Dũng | M4: Compute tools, dữ liệu eval, bộ hiển thị thẻ và thanh hành động HITL dùng chung, thẻ "Đơn chờ duyệt", panel xem đối tượng, màn Nhật ký, deploy/CI | |

Phân công chi tiết: [docs/phan-cong.md](docs/phan-cong.md)

## Tech stack
Python 3.12 · FastAPI · SQLAlchemy 2 + Alembic · LangGraph · Pydantic v2 · React 19 + Vite + Tailwind 4 · PostgreSQL (SQLite khi dev) · RAG quy chế: embedding cục bộ `intfloat/multilingual-e5-small` (384 chiều, fastembed/ONNX) + Chroma · LLM: OpenAI (`gpt-4o` sinh câu trả lời, `gpt-4o-mini` phân loại và chấm), chạy offline khi không có key

CI (GitHub Actions) chạy ruff + pytest trên Python 3.12 và lint/test/build frontend trên Node 22. Observability (Langfuse hoặc LangSmith) chưa chốt.

## Quick start

### Backend
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # để trống OPENAI_API_KEY = chạy offline; KHÔNG commit .env
alembic upgrade head      # tạo/cập nhật bảng
python scripts/seed_dev_users.py          # tài khoản mẫu (mật khẩu xem trong file)
python scripts/seed_demo_cases.py         # (tùy chọn) vài ca mẫu ở nhiều trạng thái để test theo vai trò
python scripts/seed_real_demo.py          # (tùy chọn, cần TKB thật đã nạp bằng seed_timetable.py) ca demo trên TKB thật
python scripts/build_policy_index.py      # dựng index RAG quy chế (tải model ~120 MB lần đầu); bỏ qua thì tìm từ khóa
make run
```
Kiểm tra chế độ đang chạy: `GET /health` trả `agent_mode` là `llm` hoặc `offline`. Hướng dẫn điền provider: [docs/llm-provider.md](docs/llm-provider.md).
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
- Schema thẻ, luồng và stream: [docs/card-schema.md](docs/card-schema.md)
- Schema pack YAML: [docs/pack-schema.md](docs/pack-schema.md)
- Gợi ý người dạy thay theo TKB: [docs/timetable-ranking.md](docs/timetable-ranking.md)
- RAG quy chế: [docs/policy-rag.md](docs/policy-rag.md)
- Eval: [eval/README.md](eval/README.md), kết quả: [eval/results/report.md](eval/results/report.md)
- Phân công: [docs/phan-cong.md](docs/phan-cong.md)

## Quy trình làm việc
- Nhánh: `main` luôn deploy được, không push trực tiếp. Tích hợp qua `develop`; mỗi việc một `feature/<tên>`.
- Commit: `type(scope): mô tả` (`feat`, `fix`, `docs`, `test`, `refactor`, `chore`).
- Mỗi PR cần ≥ 1 người khác review và CI (ruff + pytest) xanh.
- Hook AI log đã có sẵn trong repo; không tắt, không dùng `--no-verify`.

## Liên kết
- Repo: https://github.com/AI20K-Build-Phase-Cohort-5/P-069
- Live URL: chưa deploy (dự kiến Render + Vercel)
