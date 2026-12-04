# P-069 — Trợ lý điều phối vắng mặt & dạy thay cho trường THCS

Đội G18 / T069 · AI20K Build Phase Cohort 5 · Mentor: Nguyễn Thành Công

## Mô tả
Agent hỗ trợ quản lý vắng mặt và điều phối giáo viên dạy thay tại trường THCS: tiếp nhận đơn nghỉ → kiểm tra số dư và chính sách (có trích dẫn) → phân tích hệ quả → người duyệt quyết định (HITL) → tổ trưởng bố trí người dạy thay hoặc dạy bù (hệ thống chỉ gợi ý, cảnh báo gián đoạn) → theo dõi sau duyệt. Mở rộng từ đề BO-07. Một lõi dùng chung, cấu hình bằng domain pack (YAML); pack doanh nghiệp tối thiểu chỉ là file cấu hình để nghiệm thu G1.

**Quy trình (đã xác nhận với trường, phỏng vấn 18/11/2026):** BGH duyệt đơn, MỘT bước theo cơ sở của đơn: hiệu trưởng, hoặc thành viên BGH được hiệu trưởng ủy quyền cho cơ sở đó. Giáo viên, tổ trưởng và BGH đều tạo đơn; đơn của người có vai trò BGH chỉ hiệu trưởng duyệt; hiệu trưởng xin nghỉ ngoài hệ thống. **Tổ trưởng sắp xếp người dạy thay và không duyệt đơn**; hiệu trưởng và BGH được ủy quyền chỉ điều phối dự phòng. Không giới hạn số tiết dạy thay; gợi ý người thay tất định, cùng chuyên môn, cùng cơ sở, ưu tiên người dạy thay ít hơn. Người dạy thay không từ chối tùy ý: báo hoàn thành, hoặc xin miễn kèm lý do. Chi tiết: [docs/ontology.md](docs/ontology.md), [docs/api-contract.md](docs/api-contract.md).

**Giao diện:** một khung "Trợ lý" duy nhất: thanh bên là các luồng việc, giữa là hội thoại và thẻ có nút HITL. Trợ lý chỉ đọc và soạn nháp; mọi thao tác ghi (gửi đơn, duyệt, bố trí, ủy quyền) chỉ xảy ra khi người có quyền bấm nút trên thẻ. Chưa có key LLM thì Trợ lý tắt (trả một câu báo chưa cấu hình). Có key mà provider lỗi thì câu trả lời báo lỗi, nhưng luồng việc, thẻ và nút vẫn dùng được vì không phụ thuộc LLM. Chi tiết: [docs/ui-flow.md](docs/ui-flow.md), [docs/card-schema.md](docs/card-schema.md).

> **Dữ liệu:** dữ liệu demo là dữ liệu mẫu có nhãn. Eval có 188 ca có nhãn trong 9 bộ (engine Trường, giáo án theo tiết, quy tắc và trích dẫn, công bằng khi bố trí, quy chế, Trợ lý Trường, giải trình công bằng, trả lời theo vai trò, BO-07) cộng một bộ chạy trên thời khóa biểu thật đã ẩn danh, chỉ lưu ở `data/` trên máy (gitignore). Kết quả chưa phản ánh triển khai thực tế.

## Thành viên
| Họ tên | Vai trò | GitHub |
|---|---|---|
| Vũ Văn Trường | Team Lead, M1: lõi backend (duyệt một bước theo cơ sở + ủy quyền BGH, bố trí/xin miễn/dạy bù theo tiết, audit, RBAC), API cho khung Trợ lý (danh sách luồng + schema thẻ, nhật ký toàn trường, người dùng/cơ sở), nền frontend (API client, đăng nhập, phân quyền trang, mock), màn đăng nhập/403 và khung Nhật ký | Sz3RO |
| Vũ Xuân Trường | M2: AI layer (intake, Policy RAG, citation verifier, eval), khung Trợ lý dùng chung (sidebar luồng, ô nhắn, trạng thái chạy/LLM lỗi/rỗng) và luồng tạo đơn (S1) | |
| Lê Huy Anh | M3: Pack Trường (S-01..S-04, S-06, S-08 mức P1), thẻ điều phối theo tiết (phương án trọn ca, lập lại phương án), thẻ người thay (điện thoại), thẻ ủy quyền | |
| Nguyễn Tấn Dũng | M4: Compute tools, dữ liệu eval, bộ hiển thị thẻ và thanh hành động HITL dùng chung, thẻ "Đơn chờ duyệt", panel xem đối tượng, màn Nhật ký, deploy/CI | |

Phân công chi tiết: [docs/phan-cong.md](docs/phan-cong.md)

## Tech stack
Python 3.12 · FastAPI · SQLAlchemy 2 + Alembic · LangGraph · Pydantic v2 · React 19 + Vite + Tailwind 4 · PostgreSQL (SQLite khi dev) · RAG quy chế: embedding cục bộ `intfloat/multilingual-e5-small` (384 chiều, fastembed/ONNX) + Chroma · LLM: một client `ChatOpenAI` gọi endpoint tương thích OpenAI đặt ở `OPENAI_BASE_URL` (ví dụ gateway magpie chạy trên máy tại `http://127.0.0.1:3425/v1`; để trống là API OpenAI), tên model đặt bằng `MODEL_GENERATE` / `MODEL_CLASSIFY` / `MODEL_JUDGE`; không có key thì Trợ lý tắt. Xem [docs/llm-provider.md](docs/llm-provider.md)

Kiến trúc: [ARCHITECTURE.md](ARCHITECTURE.md) (tóm tắt, luồng dữ liệu) và [docs/architecture_diagram.md](docs/architecture_diagram.md) (4 sơ đồ Mermaid).

CI (GitHub Actions) chạy ruff + pytest trên Python 3.12 và test/build giao diện (`frontend/`) trên Node 24; test Postgres chạy trên Postgres thật. Observability (Langfuse hoặc LangSmith) chưa chốt.

## Quick start

### Chạy cả hệ thống bằng một lệnh
Cần Docker, Python 3.12 và Node 22 trở lên.
```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env      # để trống OPENAI_API_KEY = Trợ lý tắt, phần còn lại vẫn chạy; KHÔNG commit .env
make dev                  # hoặc scripts/dev.sh
```
Mở http://localhost:5273. Lệnh này bật Postgres trong Docker (nếu cổng 5432 chưa có), tạo database riêng `p069_v2`, chạy migration, seed trường mẫu, rồi chạy API ở `127.0.0.1:8000` và giao diện [frontend](frontend/README.md); Ctrl+C dừng API và giao diện. Cấu hình LLM lấy từ `.env`; `DATABASE_URL` trong `.env` không được dùng và không bị sửa.

Trường mẫu (`scripts/seed_local_demo.py`) có 42 giáo viên, 16 lớp, tên đều bịa, và bốn đơn nghỉ ở bốn trạng thái. Mật khẩu chung `dev-only-password`:

| Email | Vai trò |
|---|---|
| `teacher@demo.vn` | Giáo viên Ngữ văn; đã nghỉ một ngày gần đây, đang được bố trí dạy thay một tiết còn hạn trả lời |
| `dept_head@demo.vn` | Tổ trưởng Ngữ văn (cùng tổ với `teacher@`); còn một tiết chưa có người |
| `bgh@demo.vn`, `principal@demo.vn` | Phó hiệu trưởng, Hiệu trưởng; một đơn chờ duyệt đã có phương án |
| `admin@demo.vn` | Điều phối viên: sửa dữ liệu, xem cả trường |
| `gv01@demo.vn` … `gv42@demo.vn` | Các giáo viên còn lại (`gv18`, `gv21` là hai tài khoản đầu bảng); `gv07@` là tổ trưởng Toán |

- Đổi cổng hoặc database: `API_PORT=8010 DB_NAME=p069_thu make dev` (còn có `UI_PORT`, `DB_PORT`, `PYTHON`). Cổng đang bận thì lệnh báo chương trình nào giữ cổng rồi dừng, không tắt gì. Chỉ chạy API: `scripts/dev.sh --api-only`.
- Ngày của đơn mẫu tính từ hôm seed và không tự dời. Muốn làm lại từ đầu (mất mọi đơn trong `p069_v2`): dừng `make dev`, chạy `docker compose exec db dropdb -U p069 p069_v2`, rồi `make dev`.

### Backend
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # để trống OPENAI_API_KEY = Trợ lý tắt, phần còn lại vẫn chạy; KHÔNG commit .env
alembic upgrade head      # tạo/cập nhật bảng
python scripts/seed_dev_users.py          # tài khoản mẫu (mật khẩu xem trong file)
python scripts/seed_demo_cases.py         # (tùy chọn) vài ca mẫu ở nhiều trạng thái để test theo vai trò
python scripts/seed_real_demo.py          # (tùy chọn, cần TKB thật đã nạp bằng seed_timetable.py) ca demo trên TKB thật
python scripts/build_policy_index.py      # dựng index RAG quy chế (tải model ~120 MB lần đầu); bỏ qua thì tìm từ khóa
make run
```
Kiểm tra chế độ đang chạy: `GET /health` trả `agent_mode` là `llm` hoặc `disabled`. Hướng dẫn điền provider: [docs/llm-provider.md](docs/llm-provider.md).
Swagger UI: http://localhost:8000/docs

### Frontend
Cần API đang chạy ở cổng 8000 (đổi bằng `API_PORT`).
```bash
cd frontend
npm ci
npm run dev
```
Mở http://localhost:5273. Vite chuyển `/api` và `/health` về API nên không cần file `.env` hay CORS. Chi tiết: [frontend/README.md](frontend/README.md)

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

## Biến môi trường

Đặt trong `.env` ở thư mục gốc (chép từ [.env.example](.env.example), **không commit `.env`**). Nguồn sự thật là
`Settings` trong [src/config.py](src/config.py); biến không có ở đó thì app bỏ qua, trừ các biến ghi chú khác bên dưới.

| Biến | Tác dụng | Mặc định / ví dụ |
|---|---|---|
| `OPENAI_API_KEY` | Key của endpoint LLM. Trống hoặc chuỗi mẫu = Trợ lý tắt | trống |
| `OPENAI_BASE_URL` | Endpoint tương thích OpenAI (proxy, gateway hay model chạy trên máy). Trống = API OpenAI | trống; ví dụ `http://127.0.0.1:3425/v1` |
| `MODEL_GENERATE` | Model viết câu trả lời cuối | `gpt-4o` |
| `MODEL_CLASSIFY` | Model chọn tool ở mỗi bước ReAct | `gpt-4o-mini` |
| `MODEL_JUDGE` | Model chấm ở eval; phải khác `MODEL_GENERATE` | `gpt-4o-mini` |
| `MODEL_FALLBACK` | Model trả lời thay khi model chính lỗi hoặc quá tải (429); không dùng cho model chấm | trống |
| `LLM_TEMPERATURE` | Nhiệt độ sinh (0.0–2.0) | `0.7` |
| `LLM_REASONING_EFFORT` | `reasoning_effort` gửi kèm request cho model có suy luận; trống = không gửi | trống; ví dụ `high` |
| `LLM_STRUCTURED_METHOD` | Cách ép schema đầu ra: `json_schema`, `function_calling` (endpoint chỉ hỗ trợ tools), `json_mode` | `json_schema` |
| `LLM_TIMEOUT_SECONDS` | Thời gian chờ tối đa mỗi request LLM (giây) | `60` |
| `LLM_MAX_RETRIES` | Số lần thử lại request LLM | `1` |
| `AGENT_MAX_ITERATIONS` | Số vòng ReAct tối đa trước khi trả câu trả lời từng phần | `8` |
| `DATABASE_URL` | Chuỗi kết nối DB (driver psycopg v3, giữ scheme `postgresql+psycopg://`) | `postgresql+psycopg://p069:p069@localhost:5432/p069`; dev: `sqlite:///./data/dev.db` |
| `REDIS_URL` | Khai báo cho job nền; code hiện chưa dùng | `redis://localhost:6379/0` |
| `PACK_PATH` | Domain pack YAML, tính từ thư mục gốc repo | `packs/truong-thcs.yaml`; pack DN: `packs/bo07.yaml` |
| `POLICY_SEARCH` | Cách tra quy chế: `auto`, `vector`, `keyword` | `auto` |
| `EMBEDDING_BACKEND` | `fastembed` (model e5 trên máy), `hash` (giả, cho test), `off` | `fastembed` |
| `EMBEDDING_CACHE_DIR` | Thư mục model embedding | `./data/models` |
| `CHROMA_PERSIST_DIR` | Thư mục index Chroma | `./data/chroma` |
| `POLICY_MIN_SIMILARITY` | Ngưỡng cosine để một đoạn quy chế được coi là khớp (đọc thẳng từ biến môi trường của tiến trình, `src/services/policy_index.py`) | `0.83` |
| `APP_ENV` | `development`, `production`, `test`. `production` bắt buộc `JWT_SECRET` và chặn script seed | `development` |
| `CORS_ORIGINS` | Origin được gọi API, phân tách bằng dấu phẩy | `http://localhost:3000` |
| `APP_PORT`, `APP_HOST`, `LOG_LEVEL` | Có trong `Settings` nhưng code chưa đọc; cổng thật do lệnh `uvicorn --port` (hoặc `PORT` trong image Docker) quyết định | `8000`, `0.0.0.0`, `INFO` |
| `JWT_SECRET` | Khóa ký JWT. Dev để trống thì mỗi lần chạy tự sinh khóa (token mất hiệu lực khi restart) | trống; production ≥ 32 ký tự |
| `JWT_ALGORITHM` | Chỉ HMAC: `HS256`, `HS384`, `HS512` | `HS256` |
| `JWT_EXPIRE_MINUTES` | Hạn token (phút) | `60` |
| `LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT` | Tracing LangSmith. App chỉ dùng hai biến đầu để cảnh báo khi bật tracing với key mẫu | `false`, trống, `ai20k-agent` |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Chỉ cho `eval/run_eval.py` (cần gói `langfuse`); trống = không gắn callback | trống |
| `AI_LOG_SERVER`, `AI_LOG_API_KEY`, `AI_LOG_DIR` | Hook ghi log AI của khóa học (`scripts/submit_log.py`), không phải của app | xem `.env.example` |
| `FRONTEND_DIST` | Backend phục vụ bản build frontend cùng địa chỉ với API (image Docker đặt sẵn `/app/frontend/dist`) | không đặt khi dev |
| `PORT`, `RUN_MIGRATIONS`, `SEED_DEMO` | Chỉ trong image Docker (`scripts/docker_start.sh`): cổng, chạy `alembic upgrade head`, seed trường mẫu (`scripts/seed_local_demo.py`) | `8000`, `1`, `0` |

Giao diện không đọc biến môi trường nào lúc build: nó luôn gọi API cùng địa chỉ với trang.

## Tài khoản demo

Bộ nhỏ, dùng khi seed tay; khác bộ của `make dev` ở trên (image Docker với `SEED_DEMO=1` dùng bộ của `make dev`); hai bộ không dùng chung một database. Tạo bằng `python scripts/seed_dev_users.py`. Mật khẩu chung **`dev-only-password`**: đây là dữ liệu dev công khai trong
repo, script từ chối chạy khi `APP_ENV=production`.

| Email | Vai trò | Ghi chú |
|---|---|---|
| `teacher@demo.vn` | Giáo viên | Tổ Toán, cơ sở A |
| `dept_head@demo.vn` | Tổ trưởng | Tổ Toán, cơ sở A; điều phối người dạy thay, không duyệt đơn |
| `bgh@demo.vn` | BGH | Cơ sở A, có ủy quyền duyệt cho cơ sở A; có thêm vai trò giáo viên |
| `bgh_b@demo.vn` | BGH | Cơ sở B, **chưa** có ủy quyền |
| `principal@demo.vn` | Hiệu trưởng | Duyệt đơn mọi cơ sở |
| `admin@demo.vn` | Quản trị | Xem toàn trường |

Script còn tạo `teacher2@`, `teacher_van@`, `teacher_b@`, `dept_head_van@` để thử bố trí giữa các tổ và cơ sở. Đơn mẫu ở
nhiều trạng thái: `python scripts/seed_demo_cases.py`.

## Câu hỏi mẫu cho Trợ lý

Đăng nhập bằng tài khoản tương ứng rồi gõ vào ô nhắn (hoặc gọi `POST /api/v1/chat`). Trợ lý chỉ đọc và soạn nháp; thao
tác ghi là nút trên thẻ.

| Vai trò | Câu hỏi | Kết quả mong đợi |
|---|---|---|
| Giáo viên | Tôi xin nghỉ ốm thứ 2 tuần sau vì sốt | Thẻ nháp đơn đã điền loại nghỉ, ngày, lý do; đơn chỉ được tạo khi người dùng bấm nút trên thẻ |
| Giáo viên | Xem các đơn của tôi | Danh sách đơn của chính mình và trạng thái |
| Giáo viên | Tôi đã dạy thay bao nhiêu tiết rồi? | Số tiết đã dạy thay do code đếm, so với trung vị của tổ |
| Giáo viên | Nghỉ ốm có cần giấy khám không? | Trả lời kèm trích dẫn quy chế |
| Tổ trưởng | Tiết nào chưa có người dạy? | Các tiết trong tổ chưa bố trí và người có thể dạy thay, xếp hạng bằng code |
| Tổ trưởng | Tổ trưởng có được duyệt đơn nghỉ không? | Không: tổ trưởng điều phối, BGH duyệt (có trích dẫn) |
| Hiệu trưởng / BGH | Có đơn nào cần tôi duyệt? | Đơn chờ duyệt trong phạm vi của mình (BGH chỉ cơ sở được ủy quyền), kèm thẻ của từng đơn |
| Hiệu trưởng / BGH | Việc của tôi hôm nay là gì? | Đơn chờ duyệt và ca nghỉ hôm nay trong phạm vi của mình |

Các câu trên đều có trong bộ eval (`eval/datasets/`). Kết quả chạy tay trên API thật: [eval/results/manual-tests.md](eval/results/manual-tests.md).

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
- Eval: [eval/README.md](eval/README.md), kết quả: [eval/results/report.md](eval/results/report.md), test tay: [eval/results/manual-tests.md](eval/results/manual-tests.md)
- Phân công: [docs/phan-cong.md](docs/phan-cong.md)

## Quy trình làm việc
- Nhánh: `main` luôn deploy được, không push trực tiếp. Tích hợp qua `develop`; mỗi việc một `feature/<tên>`.
- Commit: `type(scope): mô tả` (`feat`, `fix`, `docs`, `test`, `refactor`, `chore`).
- Mỗi PR cần ≥ 1 người khác review và CI (ruff + pytest) xanh.
- Hook AI log đã có sẵn trong repo; không tắt, không dùng `--no-verify`.

## Liên kết
- Repo: https://github.com/AI20K-Build-Phase-Cohort-5/P-069
- Bản demo chạy trên một máy ảo GCE, đưa lên bằng `deploy/deploy.sh <tag>`; dữ liệu là trường mẫu, tên đều bịa
- Bản của trường chạy cạnh đó với database riêng, chế độ production, Trợ lý bật bằng `SCHOOL_OPENAI_API_KEY` trên máy ảo; nạp dữ liệu bằng `scripts/import_school.py` rồi `deploy/with_school_db.sh`, sao lưu mỗi đêm bằng `deploy/backup.sh` (dữ liệu thật chỉ nằm ở `data/`, không vào repo)
