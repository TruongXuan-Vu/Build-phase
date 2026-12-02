# Prompts — external file pattern (C2)

Thư mục này chứa prompt dưới dạng `.md` file tách khỏi code (inspire team 004 —
`prompts/*.md` với `{{placeholder}}`). Lợi ích:

- Đổi prompt KHÔNG cần sửa code.
- Copywriter / mentor review được prompt mà không cần đọc Python.
- Diff history rõ ràng trên git.

## Cấu trúc

- `handover_extract.md`: tách giáo án thành ghi chú bàn giao theo từng tiết (`src/services/handover.py`).
- `memory_summary.md`: tóm tắt trao đổi cũ thành điều trợ lý nhớ (`src/services/assistant_memory.py`).

## Loader

Placeholder viết `{{tên_biến}}`, thay bằng `str.replace` (nội dung có dấu ngoặc nhọn vẫn an toàn):

```python
from src.agents.prompts import load_prompt

prompt = load_prompt("memory_summary.md").replace("{{existing}}", existing).replace("{{conversation}}", convo)
```

Loader có cache (`@lru_cache`) nên đổi file thì phải khởi động lại server.
