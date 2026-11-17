# Architecture Diagram (Mermaid)

> **Trạng thái:** bản dùng cho Gate 1. Khi kiến trúc đổi, sửa file này trong cùng PR với code.
> Phiên bản 0.5: FSM đồng bộ với code (thêm `cancelled`, `submit` định tuyến ngay, chờ người dạy thay gồm assignment, chấp nhận, từ chối). Phiên bản 0.4: chỉ còn 1 pack mở rộng (Trường THCS) + pack DN dạng config; thông báo chỉ in-app; embedding cục bộ (384 dim); sửa các cạnh còn thiếu (INTAKE→ASM, ASM→AUDIT, NOTIF→REDIS); FSM bổ sung S-06 (chờ người thay thế xác nhận) và C-15 (luồng nghỉ đột xuất).
> Cú pháp Mermaid: mọi nhãn node bọc trong dấu ngoặc kép (tránh lỗi `(` `)` trần).

## 1. System Overview
```mermaid
graph TB
    subgraph Frontend["Frontend (Next.js + Tailwind)"]
        UI["Chat UI"]
        HITL["HITL Approval Dashboard"]
        IMPACT["Impact Dashboard"]
        ADMIN["Admin / Domain Pack Config"]
        INBOX["In-app Notifications"]
    end

    subgraph Backend["Backend (FastAPI) — Lõi dùng chung"]
        API["API Gateway + Auth JWT/RBAC"]
        INTAKE["Intake & Normalize"]
        RAG["Policy RAG + Citation Verifier"]
        COMPUTE["Compute Tools: số dư · trùng lịch · tiết thiếu · ngày làm việc"]
        SUB["Substitution & Impact Reasoning"]
        ASM["Approval State Machine (LangGraph)"]
        AUDIT["Audit Log append-only"]
        NOTIF["Notification Queue (in-app only)"]
        PACKLOAD["Pack Loader"]
    end

    subgraph Packs["Domain Packs (YAML/JSON config)"]
        P1["Pack Trường THCS"]
        P0["Pack doanh nghiệp tối thiểu (BO-07 gốc) — chỉ config"]
    end

    subgraph Data["Data Layer"]
        PG[("PostgreSQL + pgvector: case · state · audit · vector")]
        REDIS[("Redis: queue/cache")]
        LF["Langfuse: observability"]
        EMB[("Embedding local: multilingual-e5-small 384 dim + disk cache")]
    end

    subgraph LLM["LLM (API) — pin version ở W1"]
        M["Mistral (primary)"]
        G["Gemini (fallback + judge)"]
        Q["Groq (demo)"]
    end

    UI --> API
    HITL --> API
    IMPACT --> API
    ADMIN --> API
    INBOX --> API
    API --> INTAKE
    API --> ASM
    INTAKE --> RAG
    INTAKE --> COMPUTE
    INTAKE --> SUB
    INTAKE --> ASM
    RAG --> PG
    RAG --> EMB
    COMPUTE --> PG
    SUB --> PG
    ASM --> PG
    ASM --> REDIS
    ASM --> AUDIT
    AUDIT --> PG
    ASM --> NOTIF
    NOTIF --> REDIS
    NOTIF --> INBOX
    ASM --> LLM
    RAG --> LLM
    SUB --> LLM
    P1 -.->|config| PACKLOAD
    P0 -.->|config| PACKLOAD
    PACKLOAD --> INTAKE
    ASM --> LF
    RAG --> LF
```

> **Ghi chú:** C-09 thông báo **chỉ trong ứng dụng** (In-app Notifications) — không gửi email/Zalo. XD-02 rút gọn = gắn `tenant_id` vào mọi truy vấn. Embedding chạy cục bộ nên không có API call ra ngoài.

## 2. Agent Flow (ReAct loop)
```mermaid
graph TD
    START(["User request / Chat"]) --> ENTRY["entry: reset per-turn state"]
    ENTRY --> GUARD["guardrail_check: chặn prompt injection"]
    GUARD -->|bị chặn| REFUSAL["finalize: từ chối"]
    GUARD -->|hợp lệ| REASON["reason: LLM quyết định gọi tool hay trả lời"]
    REASON -->|action=tool| ACT["act: thực thi tool (code)"]
    REASON -->|đủ dữ kiện| FINALIZE["finalize: sinh câu trả lời"]
    ACT -->|tool rủi ro| HITL_NODE["human_review: interrupt + Command(resume)"]
    ACT -->|tool thường| ASSESS["assess: kiểm tra DETERMINISTIC — schema hợp lệ, đủ trường bắt buộc, validate pass"]
    HITL_NODE --> ASSESS
    ASSESS -->|validate pass + đủ trường| FINALIZE
    ASSESS -->|thiếu dữ kiện, còn vòng| REASON
    ASSESS -->|hết vòng| PARTIAL["finalize_with_partial: escape hatch"]
    FINALIZE --> ENDNODE(["END"])
    PARTIAL --> ENDNODE
    REFUSAL --> ENDNODE
```

> **Lưu ý (C-12):** điều kiện rẽ nhánh `assess` là kiểm tra xác định bằng code (schema, trường bắt buộc, validate, mâu thuẫn ngày) — **không** dùng điểm tự tin do LLM tự chấm. Trường không hợp lệ/thiếu → chuyển người xử lý.

## 3. Approval State Machine (C-06 + S-06 + C-15)
```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> L1_review: submit qua HITL gate — định tuyến ngay, dưới ngưỡng chỉ cấp 1
    draft --> urgent_review: submit — C-15 đơn đột xuất và pack bật urgent, rút gọn bước duyệt
    draft --> cancelled: giáo viên hủy
    urgent_review --> awaiting_substitute: approve — bỏ cấp theo skip_levels, thông báo in-app ưu tiên
    urgent_review --> rejected: reject
    urgent_review --> changes_requested: request_changes
    L1_review --> L2_review: approve — vượt ngưỡng số ngày
    L1_review --> awaiting_substitute: approve — dưới ngưỡng
    L1_review --> rejected: reject
    L1_review --> changes_requested: request_changes
    L1_review --> cancelled: giáo viên hủy
    L2_review --> awaiting_substitute: approve duyệt cuối
    L2_review --> rejected: reject
    L2_review --> changes_requested: request_changes
    L2_review --> cancelled: giáo viên hủy
    changes_requested --> L1_review: giáo viên sửa và gửi lại — định tuyến lại từ cấp 1
    changes_requested --> urgent_review: gửi lại khi đơn đột xuất
    changes_requested --> cancelled: giáo viên hủy
    awaiting_substitute --> awaiting_substitute: assignment giáo vụ chốt người thay, hoặc S-06 người thay từ chối — giáo vụ chốt lại, chưa tự chuyển người kế tiếp
    awaiting_substitute --> completed: S-06 người thay chấp nhận — chốt phân công
    awaiting_substitute --> submitted: hết đề xuất / quá hạn phản hồi — CHƯA LÀM
    submitted --> L1_review: định tuyến lại từ cấp 1 — CHƯA LÀM, chỉ cho đường quay về
    completed --> [*]
    rejected --> [*]
    cancelled --> [*]
```

> **Đồng bộ với code (`src/core/fsm.py`):** `submit` định tuyến ngay trong cùng thao tác của giáo viên, nên ca đi thẳng `draft` sang `L1_review` hoặc `urgent_review`; `submitted` chỉ còn cho đường quay về từ `awaiting_substitute` (chưa làm). `cancelled` (hủy ca) là trạng thái cuối thêm mới: chỉ người tạo đơn hủy được và chỉ trước khi duyệt xong; người duyệt dùng `reject`. Số cấp, vai trò mỗi cấp, ngưỡng số ngày và `skip_levels` đến từ cấu hình pack, không viết cứng L1/L2 trong code. Tổ trưởng (cấp 1) chỉ thấy và duyệt đơn của người tạo cùng tổ (`department`); hiệu trưởng duyệt cấp 2 xuyên tổ.

> **Lưu ý:** HITL bắt buộc — mọi case qua ít nhất 1 người duyệt; case vượt ngưỡng qua duyệt đa cấp (PRD §7.1). S-06 (người thay thế xác nhận) là trạng thái chờ riêng, không gộp vào `approved → completed`. C-15 (nghỉ đột xuất) là **cấu hình ưu tiên trong pack**, không phải luồng code riêng. State lưu bền vững: LangGraph checkpoint + PostgreSQL (NF-07).

## 4. Deployment
```mermaid
graph LR
    subgraph Local["Local dev (Docker Compose)"]
        LFE["Next.js dev localhost:3000"]
        LBE["FastAPI localhost:8000"]
        LDB[("PostgreSQL + pgvector")]
        LRED[("Redis")]
        LFE --> LBE
        LBE --> LDB
        LBE --> LRED
    end

    subgraph Prod["Production"]
        FE["Next.js (Vercel)"]
        BE["FastAPI (Render)"]
        DB[("Supabase PostgreSQL + pgvector")]
        R[("Redis cloud — Upstash/Railway")]
        FE --> BE
        BE --> DB
        BE --> R
    end

    subgraph External
        GH["GitHub Actions CI/CD"]
        LLM["LLM APIs: Mistral / Gemini / Groq (pin version)"]
        LF["Langfuse"]
    end

    Internet(("Internet")) --> FE
    BE --> LLM
    BE --> LF
    GH -->|Deploy| BE
    GH -->|Deploy| FE
```

> **Ghi chú:** Embedding chạy trong process BE (sentence-transformers, CPU) — không vẽ thành service ngoài. DB production là Supabase; local dev dùng Postgres trong Docker Compose.

## Nguyên tắc thiết kế
- Một lõi, domain pack là config — không fork code (XD-01); pack DN tối thiểu chỉ là file cấu hình.
- Tách tầng xác định (code) khỏi tầng ngôn ngữ (LLM) — 100% phép tính do code (§7.2, K6).
- HITL bắt buộc: agent không tự phê duyệt (§7.1).
- Audit-first: mọi quyết định ghi append-only (§7.5, C-08).
- Validation deterministic: không dựa vào LLM tự chấm (C-12).
- Pin tên model LLM ở W1; không đổi embedding model sau khi tạo bảng pgvector (384 dim).
