# Architecture Diagram (Mermaid)

> **Trạng thái:** bản dùng cho Gate 1. Khi kiến trúc đổi, sửa file này trong cùng PR với code.
> Phiên bản 0.6: FSM theo Quy trình v2 (một bước duyệt theo cơ sở, ủy quyền cho BGH, bố trí/xin miễn/dạy bù; bỏ cấp 2 và giáo vụ). Phiên bản 0.5: FSM đồng bộ với code (thêm `cancelled`, `submit` định tuyến ngay, chờ người dạy thay gồm assignment, chấp nhận, từ chối). Phiên bản 0.4: chỉ còn 1 pack mở rộng (Trường THCS) + pack DN dạng config; thông báo chỉ in-app; embedding cục bộ (384 dim); sửa các cạnh còn thiếu (INTAKE→ASM, ASM→AUDIT, NOTIF→REDIS); FSM bổ sung S-06 (chờ người thay thế xác nhận) và C-15 (luồng nghỉ đột xuất).
> Cú pháp Mermaid: mọi nhãn node bọc trong dấu ngoặc kép (tránh lỗi `(` `)` trần).

## 1. System Overview
```mermaid
graph TB
    subgraph Frontend["Frontend (React + Vite + Tailwind)"]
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

## 3. Approval State Machine (Quy trình v2: một bước duyệt theo cơ sở)
```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> awaiting_approval: submit qua HITL gate — một bước duyệt, định tuyến theo cơ sở của người tạo
    draft --> cancelled: người tạo hủy
    awaiting_approval --> awaiting_substitute: approve — hiệu trưởng hoặc BGH có ủy quyền hiệu lực cho cơ sở
    awaiting_approval --> rejected: reject
    awaiting_approval --> changes_requested: request_changes
    awaiting_approval --> cancelled: người tạo hủy
    changes_requested --> awaiting_approval: người tạo sửa và gửi lại
    changes_requested --> cancelled: người tạo hủy
    awaiting_substitute --> substitute_assigned: assign — tổ trưởng cùng tổ, hiệu trưởng, BGH ủy quyền
    awaiting_substitute --> makeup_pending: schedule_makeup — không tìm được người thay
    substitute_assigned --> completed: report_done — người thay báo hoàn thành
    substitute_assigned --> exemption_requested: request_exemption — người thay gửi lý do chính đáng
    exemption_requested --> substitute_assigned: resolve_exemption keep giữ phân công hoặc replace chọn người khác
    exemption_requested --> makeup_pending: resolve_exemption makeup xếp lịch dạy bù
    makeup_pending --> completed: report_done — người điều phối xác nhận đã dạy bù
    awaiting_substitute --> submitted: hết đề xuất hoặc quá hạn — CHƯA LÀM
    submitted --> awaiting_approval: định tuyến lại — CHƯA LÀM, chỉ cho đường quay về
    completed --> [*]
    rejected --> [*]
    cancelled --> [*]
```

> **Đồng bộ với code (`src/core/fsm.py`):** duyệt chỉ còn MỘT bước; người duyệt là hiệu trưởng (mọi cơ sở) hoặc BGH có ủy quyền hiệu lực cho `campus_id` của đơn (bảng `delegations`), một người đủ, người đến sau nhận 409. Tổ trưởng không duyệt; đơn của BGH chỉ hiệu trưởng duyệt; không ai tự duyệt đơn của mình; hiệu trưởng không tạo đơn (xin nghỉ ngoài hệ thống). Không còn ngưỡng số ngày, cấp 2, `L1_review`/`L2_review`/`urgent_review`; nghỉ đột xuất chỉ là cờ ưu tiên, không đổi luồng. `submit` định tuyến ngay nên ca đi thẳng `draft` sang `awaiting_approval` (`submitted` chỉ còn cho đường quay về, chưa làm). Người điều phối (tổ trưởng cùng tổ, hiệu trưởng, BGH ủy quyền) bố trí người thay, xử lý xin miễn và xếp dạy bù; người thay không được từ chối tùy ý, chỉ báo hoàn thành hoặc xin miễn kèm lý do. `cancelled` chỉ người tạo đơn, chỉ trước khi duyệt xong. Số cấp, vai trò và các khóa định tuyến đến từ cấu hình pack (`docs/pack-schema.md`), không viết cứng trong code. Quy trình v2 là ý kiến của thành viên nhóm, **chưa kiểm chứng với trường**.

> **Lưu ý:** HITL bắt buộc — mọi case qua ít nhất 1 người duyệt (PRD §7.1). C-15 (nghỉ đột xuất) là **cờ ưu tiên**, không phải luồng code riêng. Chờ người thay (S-06) là các trạng thái riêng `awaiting_substitute`, `substitute_assigned`, `exemption_requested`, `makeup_pending`, không gộp vào `approved → completed`. State lưu bền vững: LangGraph checkpoint + PostgreSQL (NF-07).

## 4. Deployment
```mermaid
graph LR
    subgraph Local["Local dev (Docker Compose)"]
        LFE["Vite dev localhost:3000"]
        LBE["FastAPI localhost:8000"]
        LDB[("PostgreSQL + pgvector")]
        LRED[("Redis")]
        LFE --> LBE
        LBE --> LDB
        LBE --> LRED
    end

    subgraph Prod["Production"]
        FE["React SPA (Vercel)"]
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
