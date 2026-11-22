# Architecture Diagram (Mermaid)

> **Trạng thái:** khớp với bản đã triển khai trên `develop` (sau PR #27, cập nhật 19/11/2026). Khi kiến trúc đổi, sửa file này trong cùng PR với code. Khi file này và code khác nhau thì theo code.
> Phiên bản 0.7: khung "Trợ lý" (luồng + thẻ HITL dựng ở máy chủ, SSE), agent chỉ đọc có chế độ offline, RAG bằng embedding cục bộ + Chroma, xếp hạng người dạy thay tất định, quy tắc trường đã xác nhận 18/11 (tổ trưởng điều phối, lãnh đạo dự phòng, cùng cơ sở, không trần số tiết). Phiên bản 0.6: FSM theo Quy trình v2. Phiên bản 0.4–0.5: một pack mở rộng + pack DN dạng config, FSM đồng bộ với code.
> Cú pháp Mermaid: mọi nhãn node bọc trong dấu ngoặc kép (tránh lỗi `(` `)` trần).

## 1. System Overview
```mermaid
graph TB
    subgraph Frontend["Frontend (React 19 + Vite + Tailwind 4)"]
        SHELL["Khung Trợ lý: sidebar luồng · hội thoại · panel"]
        CARDS["Bộ hiển thị thẻ + thanh nút HITL"]
        AUDITUI["Nhật ký toàn trường (lọc, xuất CSV)"]
        DELEGUI["Ủy quyền duyệt"]
        AUTHUI["Đăng nhập · chọn vai trò · 403"]
    end

    subgraph Backend["Backend (FastAPI) — lõi dùng chung"]
        API["REST API + Auth JWT/RBAC (nhiều vai trò)"]
        STREAM["POST /chat/stream (SSE: meta · status · card · done/interrupt/error)"]
        AGENT["Agent LangGraph — CHỈ ĐỌC (tool tra cứu + soạn nháp)"]
        OFFLINE["Luật offline (không cần LLM)"]
        RAG["Policy RAG + verifier trích dẫn"]
        COMPUTE["Compute: ngày làm việc · số dư phép · trùng lịch · lịch kiểm tra"]
        RANK["Xếp hạng người dạy thay tất định (TKB, cùng cơ sở, xoay vòng)"]
        CARDB["Card builder: thẻ + nút từ trạng thái · vai trò · ủy quyền"]
        THREADS["GET /threads: cần bạn · chờ người khác · đã xong"]
        FSM["FSM ca + FSM tiết (code, khóa lạc quan theo version)"]
        AUDIT["Audit log append-only"]
        PACKLOAD["Pack Loader"]
    end

    subgraph Packs["Domain Packs (YAML)"]
        P1["Pack Trường THCS"]
        P0["Pack doanh nghiệp tối thiểu (BO-07 gốc) — chỉ config"]
    end

    subgraph Data["Data Layer"]
        DB[("PostgreSQL (SQLite khi dev): ca · tiết · TKB · ủy quyền · audit")]
        CHROMA[("Chroma trên đĩa: vector quy chế")]
        EMB[("Embedding cục bộ multilingual-e5-small 384 dim (fastembed/ONNX)")]
        CORPUS["Kho văn bản quy chế (docs/policies)"]
    end

    subgraph LLM["LLM (tùy chọn)"]
        OAI["Endpoint tương thích OpenAI (OPENAI_BASE_URL): MODEL_GENERATE · MODEL_CLASSIFY · MODEL_JUDGE"]
    end

    SHELL --> STREAM
    SHELL --> THREADS
    CARDS -->|"bấm nút: REST + version"| API
    AUDITUI --> API
    DELEGUI --> API
    AUTHUI --> API
    STREAM --> AGENT
    STREAM --> CARDB
    THREADS --> CARDB
    AGENT -->|"có key"| OAI
    AGENT -->|"không có key"| OFFLINE
    AGENT --> RAG
    AGENT --> COMPUTE
    AGENT --> RANK
    RAG --> CHROMA
    RAG --> EMB
    RAG --> CORPUS
    API --> FSM
    FSM --> DB
    FSM --> AUDIT
    AUDIT --> DB
    CARDB --> FSM
    CARDB --> RANK
    RANK --> DB
    COMPUTE --> DB
    P1 -.->|config| PACKLOAD
    P0 -.->|config| PACKLOAD
    PACKLOAD --> FSM
    PACKLOAD --> RANK
    PACKLOAD --> CARDB
```

> **Ghi chú:**
> - **Agent không có tool ghi.** Mọi thao tác ghi (gửi đơn, duyệt, bố trí, xin miễn, dạy bù, ủy quyền) là nút trên thẻ; nút do card builder tính từ dữ liệu (`docs/card-schema.md`), bấm thì gọi REST kèm `version`, trùng thì `409` và tải lại.
> - Không có trung tâm thông báo riêng: việc cần xử lý hiện thành luồng ở sidebar (`GET /threads`). Không gửi email/Zalo.
> - Embedding chạy trong process backend, không gọi API ngoài. Thiếu model hoặc index thì RAG tìm từ khóa. Đoạn trích dẫn luôn lấy nguyên văn từ kho theo id, không lấy text trong Chroma.
> - XD-02 rút gọn = gắn `tenant_id` vào mọi truy vấn.
> - Observability (Langfuse hoặc LangSmith) chưa chốt nên chưa vẽ.

## 2. Agent Flow (ReAct loop, `src/agents/graph.py`)
```mermaid
graph TD
    START(["Tin nhắn người dùng (POST /chat/stream)"]) --> ENTRY["entry: reset state mỗi lượt"]
    ENTRY --> GUARD["guardrail_check: chặn prompt injection, yêu cầu ghi"]
    GUARD -->|bị chặn| FINALIZE["finalize: sinh câu trả lời / từ chối"]
    GUARD -->|hợp lệ| REASON["reason: LLM hoặc luật offline chọn tool"]
    REASON -->|gọi tool| ACT["act: chạy tool chỉ đọc (thread riêng)"]
    REASON -->|đủ dữ kiện| FINALIZE
    ACT -->|tool rủi ro| HITL_NODE["human_review: interrupt (khung giữ lại, hiện không có tool rủi ro)"]
    ACT -->|tool thường| ASSESS["assess: kiểm tra DETERMINISTIC (schema, trường bắt buộc)"]
    HITL_NODE --> ASSESS
    ASSESS -->|đủ| FINALIZE
    ASSESS -->|thiếu, còn vòng| REASON
    ASSESS -->|hết vòng| PARTIAL["finalize_with_partial: escape hatch"]
    FINALIZE --> VERIFY["verify: xóa mã trích dẫn không có trong kết quả tra cứu"]
    PARTIAL --> VERIFY
    VERIFY --> ENDNODE(["END: sự kiện done + thẻ (vd leave_draft)"])
```

> **Lưu ý:** tool của agent: xem ca của mình, trạng thái ca, tiết dạy thay của mình, tra quy chế, soạn nháp đơn, kiểm tra số dư, đếm ngày làm việc, gợi ý người thay. Điều kiện rẽ nhánh `assess` là kiểm tra bằng code, không dùng điểm tự tin do LLM tự chấm (C-12). Checkpointer: `MemorySaver` theo `thread_id`.

## 3. Approval State Machine (duyệt một bước theo cơ sở)
```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> awaiting_approval: submit — định tuyến theo cơ sở của đơn
    draft --> cancelled: người tạo hủy
    awaiting_approval --> awaiting_substitute: approve — hiệu trưởng hoặc BGH có ủy quyền cho cơ sở
    awaiting_approval --> rejected: reject
    awaiting_approval --> changes_requested: request_changes
    awaiting_approval --> cancelled: người tạo hủy
    changes_requested --> awaiting_approval: người tạo sửa và gửi lại
    changes_requested --> cancelled: người tạo hủy
    awaiting_substitute --> substitute_assigned: assign theo tiết — tổ trưởng cùng tổ (lãnh đạo dự phòng)
    awaiting_substitute --> makeup_pending: chuyển dạy bù — không có người cùng môn trống tiết
    substitute_assigned --> completed: report_done — người thay báo xong mọi tiết
    substitute_assigned --> exemption_requested: request_exemption — người thay gửi lý do
    exemption_requested --> substitute_assigned: resolve keep hoặc replace
    exemption_requested --> makeup_pending: resolve makeup
    makeup_pending --> completed: người điều phối xác nhận đã dạy bù
    completed --> [*]
    rejected --> [*]
    cancelled --> [*]
```

> **Đồng bộ với code (`src/core/fsm.py`, `src/core/period_fsm.py`):**
> - Duyệt MỘT bước: hiệu trưởng (mọi cơ sở) hoặc BGH có ủy quyền hiệu lực cho `campus_id` của đơn; một người đủ, người đến sau nhận `409`. Tổ trưởng không duyệt; đơn của người có vai trò BGH (xét **mọi** vai trò, kể cả vai trò phụ) chỉ hiệu trưởng duyệt; không ai tự duyệt đơn của mình; hiệu trưởng không tạo đơn. Đơn không có cơ sở thì chỉ hiệu trưởng duyệt.
> - Sau duyệt, bố trí **theo từng tiết** (FSM tiết: `open` → `assigned` → `done`, hoặc `exemption_requested`, `makeup`); trạng thái ca tổng hợp từ các tiết. Người điều phối là **tổ trưởng cùng tổ**; hiệu trưởng và BGH được ủy quyền chỉ điều phối khi tổ không có tổ trưởng hoặc tổ trưởng là người nghỉ (đã xác nhận với trường 18/11/2026).
> - Người dạy thay phải cùng cơ sở với đơn, đúng vai trò dạy thay (xét mọi vai trò), không trùng TKB. Không giới hạn số tiết dạy thay mỗi ngày/tuần. Xin miễn tối đa 1 lần mỗi người mỗi ca (pack).
> - Nghỉ đột xuất là cờ ưu tiên (luồng nổi lên đầu sidebar), không đổi luồng. `cancelled` chỉ người tạo, chỉ trước khi duyệt xong. Vai trò và khóa định tuyến đến từ pack (`docs/pack-schema.md`).

## 4. Deployment
```mermaid
graph LR
    subgraph Local["Local dev"]
        LFE["Vite dev localhost:3000"]
        LBE["FastAPI localhost:8000"]
        LDB[("SQLite data/dev.db hoặc PostgreSQL (Docker Compose)")]
        LCH[("Chroma + model e5 trong data/")]
        LFE --> LBE
        LBE --> LDB
        LBE --> LCH
    end

    subgraph Prod["Production (chưa deploy)"]
        FE["React SPA (Vercel)"]
        BE["FastAPI (Render, Dockerfile)"]
        DB[("PostgreSQL")]
        CH[("Chroma trên đĩa của BE")]
        FE --> BE
        BE --> DB
        BE --> CH
    end

    subgraph External
        GH["GitHub Actions CI: ruff · pytest · frontend lint/test/build"]
        LLM["OpenAI API (tùy chọn)"]
    end

    Internet(("Internet")) --> FE
    BE -.->|có key| LLM
    GH -.->|kiểm tra PR| BE
```

> **Ghi chú:** embedding chạy trong process BE (fastembed, CPU); model tải một lần bằng `scripts/build_policy_index.py`, request không tự tải model. `docker-compose.yml` có PostgreSQL và Redis cho môi trường đầy đủ; code hiện chưa dùng Redis. Deploy tự động từ CI chưa làm.

## Nguyên tắc thiết kế
- Một lõi, domain pack là config — không fork code (XD-01); pack DN tối thiểu chỉ là file cấu hình.
- Tách tầng xác định (code) khỏi tầng ngôn ngữ (LLM) — 100% phép tính và xếp hạng do code (K6).
- HITL bắt buộc, agent không tự phê duyệt: agent không có tool ghi, mọi thao tác ghi qua nút trên thẻ.
- Sản phẩm chạy được khi không có LLM (chế độ offline); thẻ và nút không phụ thuộc LLM.
- Audit-first: mọi quyết định ghi append-only (C-08), kèm "theo ủy quyền của" khi BGH duyệt.
- Validation deterministic: không dựa vào LLM tự chấm (C-12).
- Không đổi embedding model mà không dựng lại index (384 dim, fingerprint kho văn bản).
