"""Chủ sở hữu của thread chat (LangGraph): mỗi `session_id` thuộc đúng một (tenant_id, user_id).

Vì sao có: /chat và /chat/resume dùng `session_id` làm `thread_id` của checkpointer. Trước đây client tự đặt
`session_id`, nên ai biết (hoặc đoán) id của người khác đều resume/đọc được thread đó. Giờ `session_id` do SERVER
sinh (uuid) và registry này nhớ chủ của nó; route chỉ cho dùng thread của chính mình.

LƯU TRONG BỘ NHỚ, cùng vòng đời với MemorySaver của graph (src/agents/graph.py): khởi động lại tiến trình thì cả
checkpoint lẫn registry mất, session_id cũ trở thành 404. Nhiều worker uvicorn mỗi worker một registry riêng (giống
MemorySaver), nên chạy nhiều worker cần chuyển cả hai sang lưu trữ chung (vd Postgres checkpointer + bảng chủ thread).
Registry và MemorySaver chưa có giới hạn kích thước hay hết hạn.

Hành vi khi sai chủ và khi không tồn tại giống hệt nhau (`owns` đều trả False, route đều trả 404) để không lộ việc
một thread của người khác có tồn tại hay không.
"""

from __future__ import annotations

import threading
import uuid


class ChatThreadRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._owners: dict[str, tuple[str, str]] = {}
        self._by_user: dict[tuple[str, str], str] = {}

    def create(self, tenant_id: str, user_id: str) -> str:
        """Sinh một session_id mới (uuid4 hex) và gắn cho (tenant_id, user_id)."""
        with self._lock:
            while True:  # uuid4 trùng gần như không xảy ra; vòng lặp chỉ để loại trừ hẳn
                session_id = uuid.uuid4().hex
                if session_id not in self._owners:
                    self._owners[session_id] = (tenant_id, user_id)
                    return session_id

    def for_user(self, tenant_id: str, user_id: str) -> str:
        """Cuộc trò chuyện DUY NHẤT của người dùng (docs/ui-v2.md: không có "phiên mới"): lần đầu sinh id, sau đó trả lại
        đúng id đó. Thread cũ tạo bằng `create` vẫn dùng được (tương thích client cũ)."""
        key = (tenant_id, user_id)
        with self._lock:
            sid = self._by_user.get(key)
            if sid is not None:
                return sid
        sid = self.create(tenant_id, user_id)
        with self._lock:
            return self._by_user.setdefault(key, sid)

    def owns(self, session_id: str, tenant_id: str, user_id: str) -> bool:
        """`session_id` có tồn tại VÀ thuộc đúng (tenant_id, user_id) này không."""
        with self._lock:
            return self._owners.get(session_id) == (tenant_id, user_id)

    def clear(self) -> None:
        """Xóa toàn bộ (dùng trong test)."""
        with self._lock:
            self._owners.clear()
            self._by_user.clear()


# Một registry cho cả tiến trình, cùng vòng đời với MemorySaver của `agent`.
chat_threads = ChatThreadRegistry()
