# CLAUDE.md — Project context cho Claude Code (C4/C5)

> Inspire team 001 (PROJECT_CONTEXT Quick Rehydrate) + team 008 (CLAUDE.md structure).

## Quick Rehydrate (≤ 60s)

Đọc nhanh khi mất context:
- **Đây là**: AI20K Agent Template — starter code cho học viên VinUni build AI Agent.
- **Stack**: Python 3.12, FastAPI, LangGraph 1.x, LangChain 1.x, Pydantic v2.
- **Trợ lý cần LLM thật**: không có OPENAI_API_KEY thì Trợ lý tắt (một câu cố định, `/health` báo
  `agent_mode: "disabled"`); đơn, duyệt, phân công vẫn chạy (xem `src/services/llm.py`, `src/agents/graph.py`).
- **Chạy server**: `uvicorn src.main:app --reload` → http://localhost:8000/docs
- **Chạy test**: `pytest tests/ -v`
- **Chạy eval**: `python eval/run_eval.py` (bộ hàm thuần, không cần key); `--llm` thêm bộ Trợ lý, 3 lượt

## Current Invariants (để không drift)

- **Source of truth kỹ thuật**: code trong `src/`. File `.md` (kể cả file này) chỉ là
  tóm tắt — khi mâu thuẫn, CODE WINS (inspire team 011 source-of-truth rule).
- **Agent graph**: `src/agents/graph.py` — ReAct harness loop: guardrail → reason → act
  (tools, HITL interrupt cho risky tools) → assess → finalize (escape hatch max-iterations).
  Đừng thêm node mà không cập nhật state schema.
- **Prompts**: nằm ở `prompts/*.md` (external file, `{{placeholder}}`). KHÔNG nhúng
  prompt dài trong Python string.
- **An toàn đầu vào**: `src/agents/guardrails.py` chặn prompt injection; `src/agents/guards.py` trả lời cố định khi có
  dấu hiệu tự hại (`crisis_reply`) và khi người dùng bảo trợ lý ghi hộ (`write_refusal`). Không chặn từ khóa bệnh (khó thở, ra máu):
  đó là lý do xin nghỉ hợp lệ.
- **Logging hooks**: `.claude/.cursor/.codex/.gemini/.github` auto-log prompt vào
  `.ai-log/`. KHÔNG disable, KHÔNG bypass `--no-verify`.

## Commands hay dùng

```bash
make dev           # cả hệ thống trên máy: Postgres, database p069_v2, dữ liệu mẫu, API :8000, giao diện v2 :5273
make test          # pytest
make lint          # ruff check
make run           # uvicorn
python eval/run_eval.py
```

## Kiến trúc

```
src/agents/
  graph.py            # LangGraph orchestration (guardrail, retry loop, HITL)
  guards.py           # luật từ khóa chạy TRƯỚC LLM ở production (tự hại, gửi đơn, từ chối ghi, số liệu đồng nghiệp)
  verifier.py         # kiểm câu trả lời cuối bằng code (tự nhận đã ghi, trích dẫn bịa)
  state.py            # AgentState TypedDict
  prompts.py          # loader của prompts/*.md
  personas.py         # persona registry (frozen dataclass)
  nodes/              # reason, act, assess, human_review, finalize (ReAct loop)
  tools/              # tool tra cứu (domain, overview, fairness, datachange) và tool gửi đơn có HITL (actions)
prompts/              # handover_extract.md, memory_summary.md
eval/                 # run_eval.py: bộ hàm thuần (engine, quy tắc/trích dẫn, quy chế, bàn giao, fairness_assign) tất định, CI;
                      # bộ Trợ lý (school_assistant, fairness, roles, bo07) chỉ với --llm, 3 lượt; TKB thật ở data/
```

## Quy tắc và cái gì chặn

Lỗi agent đã lặp lại trong repo này, và thứ làm cho lỗi đó không lọt được. Khi người vận hành sửa lại một lỗi: sửa,
rồi thêm dòng ở đây. Quy tắc đã có mà chưa gì chặn thì lần lặp lại phải chặn được bằng kiến trúc, kiểu, lint hoặc test.

| Quy tắc | Cái gì chặn |
|---|---|
| Tài liệu chỉ nhắc endpoint và khóa pack mà code có; bỏ tính năng thì xóa luôn phần tài liệu của nó (đã lặp: ủy quyền duyệt) | `tests/test_docs_match_code.py` (route trong `app.openapi()`, yaml mẫu nạp được qua `parse_pack`, khóa `approval` có trong `ApprovalRule`) |
| Thêm endpoint ghi cho ca hay dạy thay thì thêm nút trên thẻ; nút bấm được thì endpoint nhận, nút khóa thì endpoint từ chối | `tests/test_cards/test_actions_match_endpoints.py` (hai chiều; ngoại lệ có lý do ở `NO_CASE_CARD_BUTTON`) |
| Luật chạy trước LLM ở production nằm ở `src/agents/guards.py` (gọi qua `guard_route`); không viết luật từ khóa chọn tool thay LLM | Kiến trúc: `src/agents/offline.py` không còn; không có khóa API thì Trợ lý tắt (`DISABLED_TEXT` ở `src/agents/graph.py`) |
| Việc phải đứng lớp của một người gồm cả dạy thay đã nhận và dạy bù đã hẹn (`periods.duties_on`), không chỉ thời khóa biểu gốc; kiểm tra nghỉ và phân công phải đúng cả hai chiều | `tests/test_cases/test_leave_vs_duties.py` |
| Ghi `TimetableSlot` thì gọi `lock_timetable(session, tenant_id)` trong cùng giao dịch | `tests/test_timetable_writers_lock.py` |
| Tool tra cứu của Trợ lý đọc DB qua `ctx.read_only_session()`: cơ sở dữ liệu từ chối ghi, không dựa vào việc tool tự giữ ý | `tests/test_agents/test_read_only_session.py` (SQLite luôn chạy; Postgres khi có `P069_TEST_PG_URL`) |
| Trợ lý cần đọc thêm dữ liệu trường thì thêm bộ vào `DATASETS` (`src/agents/tools/school_data.py`), gọi hàm dịch vụ đã kiểm quyền; không cho LLM viết SQL | `tests/test_cases/test_school_data_tool.py` (quyền từng vai trò), `tests/test_agents/test_tools.py` (danh sách tool cố định) |
| Trạng thái của Trợ lý mà người dùng còn cần ở lần bấm sau thì không nằm trong bộ nhớ tiến trình; một người chỉ chạy một lượt tại một thời điểm, kể cả ở hai tiến trình (đi qua `chat_threads.turn`) | `tests/test_assistant/test_two_servers_pg.py` (hai uvicorn thật, khi có `P069_TEST_PG_URL`; CI chưa có Postgres nên bỏ qua) |
| Nâng `langgraph-checkpoint-postgres` mà bảng của nó đổi thì thêm revision alembic | `tests/test_assistant/test_chat_threads.py` |
| Prompt dài nằm ở `prompts/*.md`, không nhúng trong Python | Chưa gì chặn. Còn hai chỗ vi phạm: `reason_node._REASON_PROMPT`, `finalize_node._GENERATE_PROMPT` (dời ở đợt tái cấu trúc tầng agent) |
| Bộ Trợ lý trong eval chỉ chạy bằng LLM thật (agent của server), 3 lượt, chấm theo lượt thấp nhất; không thêm bộ suy luận thay LLM cho eval | `tests/test_eval/test_run_eval.py` (`test_default_run_is_pure_functions_only_and_never_asks_the_assistant`, `test_llm_run_reports_every_round_and_gates_on_the_lowest`, `test_llm_run_asks_the_servers_agent`) |
| Gộp nhánh làm song song thì chạy cả bộ test sau khi gộp, sửa test còn khẳng định luật cũ (đã lặp: f8755ee, 8a98739) | Chưa gì chặn khi gộp cục bộ; CI chỉ chạy cho `main` và `develop` |
| Agent trong worktree: kiểm `git log -1` là nhánh đang làm trước khi sửa | Ngoài repo: harness tạo worktree từ `main` |
| Không tắt hook ghi log, không `--no-verify` | Chỉ là quy tắc |

## Quyết định kỹ thuật (ADR ngắn)

- **Trợ lý cần LLM thật** (02/12/2026, thay "Mock-first LLM"): bỏ bộ luật từ khóa chọn tool và tách giáo án bằng luật,
  vì mỗi tool phải viết hai lần và eval offline không đo thứ người dùng gặp (`docs/ke-hoach-bo-offline.md`). Không có
  key thì Trợ lý tắt, phần còn lại vẫn chạy ngay khi clone. Test qua /chat dùng LLM giả `scripted_agent`
  (`tests/conftest.py`).
- **External prompt files**: tách prompt khỏi code → mentor review được, diff rõ.
- **An toàn bằng code, không chỉ bằng prompt**: guardrails, guards và verifier chạy ngoài LLM → jailbreak không bỏ qua được.
- **Retry loop trong graph**: dùng conditional edge thay vì try/except đệ quy.
