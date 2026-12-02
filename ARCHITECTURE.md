# Kiến trúc P-069

> Tóm tắt kiến trúc đang chạy trên `develop` (đối chiếu code ngày 22/11/2026). Bốn sơ đồ chi tiết (tổng quan, luồng agent
> ReAct, máy trạng thái duyệt, triển khai) nằm ở [docs/architecture_diagram.md](docs/architecture_diagram.md). Khi tài
> liệu và code khác nhau thì theo code trong `src/`.

## Tổng quan

P-069 là trợ lý điều phối giáo viên vắng mặt và dạy thay cho trường THCS. Giao diện React gọi một backend FastAPI. Backend
có hai phần tách bạch:

- **Lõi nghiệp vụ tất định** (code, không LLM): máy trạng thái ca và tiết, xếp hạng người dạy thay theo thời khóa biểu,
  tính ngày làm việc và số dư phép, dựng thẻ kèm nút theo vai trò, ghi audit. Mọi thao tác ghi (gửi đơn, duyệt, bố trí,
  xin miễn, dạy bù, phân công) chỉ đi qua REST khi người có quyền bấm nút trên thẻ.
- **Trợ lý LangGraph chỉ đọc**: vòng ReAct gọi 13 tool tra cứu và một tool soạn nháp đơn, không có tool ghi
  (`RISKY_TOOL_NAMES` rỗng, `src/agents/tools/__init__.py`). Có `OPENAI_API_KEY` thật thì gọi LLM qua endpoint tương
  thích OpenAI; không có key thì Trợ lý tắt và trả một câu cố định (`DISABLED_TEXT`, `src/agents/graph.py`). Luật trong
  `src/agents/guards.py` chạy trước LLM (gửi đơn qua xác nhận, từ chối yêu cầu ghi, số liệu dạy thay của đồng nghiệp).

Quy trình nghiệp vụ (duyệt, bố trí, vai trò) cấu hình bằng domain pack YAML (`packs/truong-thcs.yaml`, `packs/bo07.yaml`),
chọn bằng `PACK_PATH`.

## Sơ đồ thành phần

```mermaid
graph TB
    subgraph FE["Frontend (React 19 + Vite + Tailwind 4)"]
        SHELL["Khung Trợ lý: sidebar luồng · hội thoại · panel"]
        CARDS["Thẻ + thanh nút HITL"]
        PAGES["Đăng nhập/chọn vai trò · Nhật ký"]
    end

    subgraph BE["Backend FastAPI (src/main.py, prefix /api/v1)"]
        AUTH["auth: /auth/login, /auth/switch-role, /me (JWT + RBAC)"]
        CHAT["chat: /chat, /chat/stream (SSE), /chat/resume"]
        REST["cases · cover · threads · directory · data-changes"]
        AGENT["Agent LangGraph chỉ đọc (src/agents/graph.py)"]
        OFF["Trợ lý tắt: một câu cố định (DISABLED_TEXT)"]
        TOOLS["13 tool đọc + 1 tool soạn nháp (src/agents/tools/)"]
        CARDB["Card builder (src/services/cards.py)"]
        FSM["FSM ca + FSM tiết (src/core/fsm.py, period_fsm.py)"]
        RANK["Xếp hạng người dạy thay (src/core/ranking.py, services/substitutes.py)"]
        RAG["RAG quy chế + verifier trích dẫn (services/policy*.py, agents/verifier.py)"]
        AUDIT["Audit log append-only (services/audit.py)"]
        PACK["Pack loader (src/packs/)"]
    end

    subgraph DATA["Dữ liệu"]
        DB[("PostgreSQL (SQLite khi dev): người dùng · ca · tiết · TKB · audit")]
        CHROMA[("Chroma trên đĩa: vector quy chế")]
        EMB["Embedding cục bộ multilingual-e5-small (fastembed/ONNX)"]
        CORPUS["Văn bản quy chế docs/policies/"]
    end

    LLM["LLM qua endpoint tương thích OpenAI (OPENAI_BASE_URL; tùy chọn)"]
    YAML["packs/*.yaml"]

    SHELL -->|"SSE"| CHAT
    SHELL --> REST
    CARDS -->|"bấm nút: REST + version"| REST
    PAGES --> AUTH
    PAGES --> REST
    CHAT --> AGENT
    CHAT --> CARDB
    AGENT -->|"có key"| LLM
    AGENT -->|"không có key"| OFF
    AGENT --> TOOLS
    TOOLS --> RAG
    TOOLS --> RANK
    TOOLS --> DB
    REST --> FSM
    REST --> CARDB
    CARDB --> FSM
    CARDB --> RANK
    FSM --> DB
    FSM --> AUDIT
    AUDIT --> DB
    RANK --> DB
    RAG --> CHROMA
    RAG --> EMB
    RAG --> CORPUS
    YAML -.-> PACK
    PACK --> FSM
    PACK --> RANK
    PACK --> CARDB
```

## Luồng dữ liệu

**Hỏi Trợ lý** (`POST /api/v1/chat/stream`, hoặc `/chat` trả JSON một lần):

1. Frontend gửi tin nhắn kèm JWT. Backend lấy người dùng, vai trò hiện tại và pack, rồi chạy graph theo `thread_id` của
   người đó. Checkpoint nằm ở Postgres và bị xóa khi lượt xong mà không còn câu hỏi chờ; hai lượt của một người không chạy
   chồng nhau, kể cả ở hai tiến trình (khóa `pg_advisory_xact_lock`, `src/services/chat_threads.py`).
2. `entry` đặt lại state của lượt. `guardrail_check` chặn prompt injection bằng code; bị chặn thì đi thẳng
   tới `finalize` để trả lời từ chối.
3. `reason` (luật của `guards.py`, rồi LLM) chọn tool. `act` chạy tool chỉ đọc trên DB với phạm vi của người hỏi (giáo viên chỉ
   thấy dữ liệu của mình). Có nhánh `human_review` (interrupt) cho tool rủi ro, hiện không tool nào đi qua.
4. `assess` kiểm tra kết quả bằng code (schema, trường bắt buộc), không dựa vào điểm LLM tự chấm. Thiếu dữ kiện thì quay
   lại `reason`; quá `AGENT_MAX_ITERATIONS` vòng thì `finalize_with_partial`.
5. `finalize` viết câu trả lời; `verify` xóa mã trích dẫn quy chế không có trong kết quả tra cứu.
6. Stream trả các sự kiện `meta`, `status`, token câu trả lời (chỉ khi chạy LLM), `card`, rồi `done`. Thẻ dựng từ DB cho
   đúng người gọi, không do LLM sinh. LLM lỗi giữa chừng thì stream trả sự kiện `error` (`llm_unavailable`); chế độ chỉ chọn
   theo việc có key hay không.

**Bấm nút trên thẻ** (ví dụ `POST /api/v1/cases/{id}/decision`, `/assignment`):

1. Nút gửi kèm `version` của ca. Backend kiểm tra quyền theo vai trò.
2. FSM kiểm tra chuyển trạng thái hợp lệ; trùng `version` (có người xử lý trước) thì trả `409`.
3. Ghi trạng thái mới và một dòng audit trong cùng giao dịch. Sidebar đọc lại luồng việc qua `GET /api/v1/threads`.

**Tra quy chế**: `lookup_policy` tìm trong index Chroma (embedding chạy trong tiến trình backend, không gọi API ngoài).
Chưa dựng index hoặc thiếu model thì rơi về tìm từ khóa. Đoạn trích luôn lấy nguyên văn từ kho `docs/policies/` theo id.

## Tool của Trợ lý

Đăng ký ở `src/agents/tools/__init__.py`, đều chỉ đọc, trừ `draft_leave_request` chỉ soạn nháp (người dùng tự bấm gửi):

| Nhóm | Tool |
|---|---|
| Ca và tiết của mình | `list_my_cases`, `get_case_status`, `list_my_substitute_periods`, `get_handover_note` |
| Nghỉ phép | `check_leave_balance`, `count_working_days`, `draft_leave_request` |
| Quy chế | `lookup_policy` |
| Đọc dữ liệu trường | `read_school_data`: LLM chỉ chọn bộ dữ liệu (`timetable`, `staff`) và bộ lọc; code gọi đúng hàm dịch vụ mà giao diện dùng, với quyền của người hỏi, trong phiên chỉ đọc. Thêm dữ liệu mới thì thêm một mục vào `DATASETS`, không thêm tool |
| Điều phối, theo vai trò | `suggest_substitutes`, `cases_to_approve`, `my_work_overview`, `absences_in_range` (ai nghỉ trong tuần hay khoảng ngày) |
| Công bằng dạy thay | `my_substitute_summary`, `explain_assignment` |

## Triển khai

- **Dev**: Vite `localhost:3000` gọi FastAPI `localhost:8000`; DB là PostgreSQL (`docker compose up -d db`) hoặc SQLite.
- **Một image Docker** (`Dockerfile`): build frontend với `VITE_API_URL=/`, backend phục vụ `frontend/dist` cùng địa chỉ
  với API khi đặt `FRONTEND_DIST`. Image không chứa `data/` (thời khóa biểu thật, model, index).
- `docker-compose.yml` có `db` (pgvector/pg16), `redis` và `backend`. Code hiện chưa dùng Redis (chỉ có biến
  `REDIS_URL` trong config).
- Chưa có deploy production tự động từ CI. CI (GitHub Actions) chạy ruff, pytest và lint/test/build frontend.

## Bảo mật và dữ liệu

- JWT ký HMAC; `APP_ENV=production` bắt buộc `JWT_SECRET` dài ít nhất 32 ký tự (`src/config.py`).
- Guardrail bằng code, chạy ngoài LLM: `src/agents/guardrails.py` (prompt injection, lộ khóa), `src/agents/guards.py`
  (dấu hiệu tự hại, yêu cầu ghi hộ), `src/agents/verifier.py` (câu trả lời tự nhận đã ghi, trích dẫn bịa).
- Checkpoint của Trợ lý có lời nhắn và tên người dùng. Nó bị xóa khi lượt xong mà không còn câu hỏi chờ; lượt lỗi hay bị ngắt
  giữa chừng thì lượt sau xóa. Mã thread tính từ (trường, người dùng) đã đăng nhập nên người khác không mở được. Phiên DB và `ToolContext` không được ghi xuống.
- Thời khóa biểu thật chỉ nằm ở `data/` trên máy (gitignore), giáo viên ẩn danh thành mã `GV01`… Báo cáo eval chỉ in số
  đếm của bộ này.

## Quyết định thiết kế

| Quyết định | Lựa chọn | Lý do |
|---|---|---|
| Ghi dữ liệu | Chỉ qua nút trên thẻ, agent không có tool ghi | HITL bắt buộc, LLM không tự duyệt hay bố trí |
| Tính toán, xếp hạng | Code tất định | Kết quả kiểm chứng được, eval lặp lại được |
| LLM | `ChatOpenAI` + `OPENAI_BASE_URL` | Đổi provider tương thích OpenAI bằng `.env`, không sửa code |
| Chạy không LLM | Trợ lý tắt, phần còn lại chạy | Mỗi tool viết một lần; eval Trợ lý đo đúng LLM của server |
| Cấu hình miền | Domain pack YAML | Một lõi cho trường THCS và pack doanh nghiệp BO-07 |
| Vector store | Chroma + embedding cục bộ | Không gửi văn bản quy chế ra ngoài |
| Đồng thời | Khóa lạc quan theo `version` | Hai người bấm cùng lúc thì người sau nhận `409` |
