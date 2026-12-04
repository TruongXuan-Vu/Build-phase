# Bật LLM thật cho Trợ lý

Không có key thì Trợ lý **tắt**: mọi câu chat nhận một câu báo chưa cấu hình, phần còn lại của ứng dụng chạy bình
thường. Điền key OpenAI thật thì Trợ lý gọi LLM. Code thắng tài liệu: logic ở `src/services/llm.py` (`llm_enabled`, `mode_info`) và
`src/agents/graph.py` (`default_fns`).

## 1. Điền provider trong `.env`

`.env` không nằm trong git. Sửa trực tiếp trên máy, không commit:

```dotenv
OPENAI_API_KEY=sk-...                # key thật. Để trống hoặc để chuỗi mẫu thì Trợ lý tắt
MODEL_GENERATE=gpt-4o                # câu trả lời cuối (finalize_node)
MODEL_CLASSIFY=gpt-4o-mini           # chọn tool từng bước ReAct (reason_node)
MODEL_JUDGE=gpt-4o-mini              # chấm điểm ở eval/judge.py; PHẢI khác MODEL_GENERATE, nếu trùng app báo lỗi
LANGCHAIN_TRACING_V2=false           # để false nếu không dùng LangSmith
```

- **LangSmith:** nếu `LANGCHAIN_API_KEY` vẫn là chuỗi mẫu (ví dụ `your-langsmith-key-here`), giữ
  `LANGCHAIN_TRACING_V2=false`. Bật tracing với key giả chỉ làm log đầy lỗi 401. Khi tracing bật mà key là chuỗi mẫu,
  app in cảnh báo lúc khởi động.
- **Chuỗi được coi là mẫu:** rỗng, hoặc có `your-key`, `sk-your`, `<`, `changeme`, `xxx`. Gặp chuỗi mẫu thì Trợ lý
  tắt thay vì gọi OpenAI để nhận lỗi 401.
- **Provider khác** (Anthropic, Google SDK gốc): **chưa nối**, vì `get_llm` hiện chỉ tạo
  `ChatOpenAI`. Muốn dùng thì phải sửa `src/services/llm.py`. Provider có API **tương thích OpenAI** (proxy, model chạy
  local) thì dùng được ngay qua `OPENAI_BASE_URL`, xem mục 1b.

## 1b. Endpoint tương thích OpenAI (proxy hoặc model local)

```dotenv
OPENAI_API_KEY=<key của proxy>       # proxy local cũng cần chuỗi khác rỗng và không phải chuỗi mẫu
OPENAI_BASE_URL=http://127.0.0.1:3425/v1
MODEL_GENERATE=<model id của proxy>
MODEL_CLASSIFY=<model id của proxy>
MODEL_JUDGE=<model id KHÁC MODEL_GENERATE>
LLM_REASONING_EFFORT=high            # chỉ khi model có suy luận; trống = không gửi
LLM_STRUCTURED_METHOD=function_calling
```

- `LLM_STRUCTURED_METHOD`: agent cần đầu ra đúng schema (`AgentDecision`, `FinalAnswer`). Mặc định `json_schema` hợp với
  OpenAI. Endpoint chỉ khai báo `tools` (không có `response_format`) thì đặt `function_calling`: thử với một proxy local,
  `function_calling` nhanh hơn và giữ đúng giá trị enum, còn `json_schema` không bị ép chặt nên model tự đặt nhãn.
- Danh sách model và tham số hỗ trợ: `GET <OPENAI_BASE_URL>/models`.
- `/health` trả `llm_provider` là `openai-compatible (host:port)` và `reasoning_effort`; không trả key hay đường dẫn đầy đủ.
- Chi phí trong `eval/cost_benchmark.py` chỉ có giá cho model OpenAI; model khác báo "chưa có giá".

## 2. Khởi động lại backend

Settings được đọc **một lần** khi tiến trình chạy (`get_settings` có cache). `--reload` chỉ theo dõi file `.py`, nên sửa
`.env` xong phải dừng hẳn backend rồi chạy lại:

```bash
.venv/Scripts/python -m uvicorn src.main:app --reload --port 8000
```

Trong app Claude, cấu hình `backend` ở `.claude/launch.json` chạy đúng lệnh này với `DATABASE_URL=sqlite:///./data/dev.db`:
dừng server rồi khởi động lại.

## 3. Biết đang chạy chế độ nào

- **Log khởi động** in một trong hai dòng:
  - `Trợ lý: LLM thật (OpenAI, generate=gpt-4o, classify=gpt-4o-mini)`
  - `Trợ lý: tắt (chưa có OPENAI_API_KEY thật); phần còn lại của ứng dụng chạy bình thường`
- **Endpoint:** `GET http://localhost:8000/health` trả về các trường sau, và không bao giờ trả key:

  | Trường | Giá trị |
  |---|---|
  | `agent_mode` | `llm` hoặc `disabled` |
  | `llm_provider` | `openai` khi chạy LLM |
  | `model_generate`, `model_classify`, `model_judge`, `model_fallback` | chỉ có khi `agent_mode` là `llm` |
  | `policy_search` | `vector` hoặc `keyword`, xem `docs/policy-rag.md` |
  | `embedding_model` | model đang dùng để tra quy chế |

## 4. Eval bộ Trợ lý bằng LLM thật

```bash
python eval/run_eval.py --suite bo07 --llm --strict
```

- Bộ Trợ lý (`school_assistant`, `fairness`, `roles`, `bo07`) chỉ chạy với `--llm`, bằng đúng agent của server, 3 lượt.
  `eval/results/report_llm.md` ghi điểm từng lượt và lượt thấp nhất; `--strict` so lượt thấp nhất với ngưỡng.
- Bộ `bo07` có 20 ca. Mỗi ca tốn vài lượt gọi: model classify cho mỗi bước, model generate cho câu trả lời cuối.
- Bộ hàm thuần (`school`, `rules`, `policy`, `handover`...) không gọi LLM: `python eval/run_eval.py`, ghi
  `eval/results/report.md`.
- Ngưỡng đạt nằm ở `eval/thresholds.yaml`. Chạy eval trên đúng model của server (xem `eval/README.md`).

**Lưu ý dữ liệu:** ở chế độ LLM, câu hỏi và kết quả tool (gồm tên người dùng trong DB) được gửi tới OpenAI. DB dev nạp từ
thời khóa biểu thật chỉ chứa mã ẩn danh (`gvNN@demo.vn`), nhưng **lý do nghỉ** do người dùng gõ vẫn được gửi đi. Chỉ dùng
LLM thật với dữ liệu mà trường đã đồng ý gửi ra ngoài.
