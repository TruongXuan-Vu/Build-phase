from __future__ import annotations

import threading
import uuid


class ChatThreadRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._owners: dict[str, tuple[str, str]] = {}
        self._by_user: dict[tuple[str, str], str] = {}

    def create(self, tenant_id: str, user_id: str) -> str:
        with self._lock:
            while True:
                session_id = uuid.uuid4().hex
                if session_id not in self._owners:
                    self._owners[session_id] = (tenant_id, user_id)
                    return session_id

    def for_user(self, tenant_id: str, user_id: str) -> str:
        key = (tenant_id, user_id)
        with self._lock:
            sid = self._by_user.get(key)
            if sid is not None:
                return sid
        sid = self.create(tenant_id, user_id)
        with self._lock:
            return self._by_user.setdefault(key, sid)

    def owns(self, session_id: str, tenant_id: str, user_id: str) -> bool:
        with self._lock:
            return self._owners.get(session_id) == (tenant_id, user_id)

    def clear(self) -> None:
        with self._lock:
            self._owners.clear()
            self._by_user.clear()


chat_threads = ChatThreadRegistry()
