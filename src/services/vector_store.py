"""Vector store cho kho quy chế, sau một interface nhỏ để thay Chroma bằng pgvector mà không sửa chỗ gọi.

- `ChromaStore`: Chroma persistent (mặc định `data/chroma`, biến `CHROMA_PERSIST_DIR`), khoảng cách cosine.
- `MemoryStore`: tìm vét cạn trong bộ nhớ, cho test.

Mỗi collection mang `fingerprint` (băm của tên embedder và toàn bộ nội dung đoạn): build lại khi nội dung không đổi
là bỏ qua; nội dung hay model đổi thì xóa và dựng lại, nên chạy lại script bao nhiêu lần cũng an toàn.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parents[2]


def setting(env: str, attr: str, default: str) -> str:
    """Biến môi trường thắng, sau đó tới .env (src/config.py), cuối cùng là mặc định."""
    if os.environ.get(env):
        return os.environ[env]
    try:
        from src.config import get_settings

        return str(getattr(get_settings(), attr, default) or default)
    except Exception:  # cấu hình lỗi không được chặn đường rơi về tìm từ khóa
        return default


@dataclass(frozen=True)
class Hit:
    id: str
    similarity: float  # cosine, 1 là giống hệt


class VectorStore(Protocol):
    def fingerprint(self, name: str) -> str | None: ...

    def replace(
        self, name: str, fingerprint: str, ids: list[str], vectors: list[list[float]], documents: list[str]
    ) -> None: ...

    def query(self, name: str, vector: list[float], k: int) -> list[Hit]: ...

    def count(self, name: str) -> int: ...


def default_chroma_dir() -> Path:
    raw = setting("CHROMA_PERSIST_DIR", "chroma_persist_dir", "data/chroma")
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def _ensure_writable_temp() -> None:
    """Lõi Rust của Chroma (1.x) cần ghi vào TEMP; TEMP không ghi được thì báo "unable to open database file" dù thư mục
    index ghi được. Khi đó chuyển TEMP/TMP của tiến trình sang data/tmp (đã gitignore)."""
    import tempfile
    import uuid

    # Thử ghi đúng một lần (tempfile.NamedTemporaryFile trên Windows thử lại hàng nghìn tên khi bị từ chối quyền)
    probe = Path(os.environ.get("TEMP") or tempfile.gettempdir()) / f"p069-probe-{uuid.uuid4().hex}"
    try:
        probe.write_bytes(b"")
        probe.unlink()
        return
    except OSError:
        pass
    fallback = ROOT / "data" / "tmp"
    fallback.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = str(fallback)
    tempfile.tempdir = None


class ChromaStore:
    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        _ensure_writable_temp()
        import chromadb
        from chromadb.config import Settings

        self.path = Path(path) if path else default_chroma_dir()
        self._client = chromadb.PersistentClient(path=str(self.path), settings=Settings(anonymized_telemetry=False))

    def _get(self, name: str):
        try:
            return self._client.get_collection(name)
        except Exception:  # chưa có collection (Chroma đổi kiểu lỗi giữa các bản)
            return None

    def fingerprint(self, name: str) -> str | None:
        col = self._get(name)
        return (col.metadata or {}).get("fingerprint") if col is not None else None

    def replace(
        self, name: str, fingerprint: str, ids: list[str], vectors: list[list[float]], documents: list[str]
    ) -> None:
        if self._get(name) is not None:
            self._client.delete_collection(name)
        col = self._client.create_collection(name, metadata={"hnsw:space": "cosine", "fingerprint": fingerprint})
        if ids:
            col.add(ids=ids, embeddings=vectors, documents=documents)

    def query(self, name: str, vector: list[float], k: int) -> list[Hit]:
        col = self._get(name)
        if col is None or col.count() == 0:
            return []
        res = col.query(query_embeddings=[vector], n_results=min(k, col.count()), include=["distances"])
        return [Hit(i, 1.0 - float(d)) for i, d in zip(res["ids"][0], res["distances"][0], strict=True)]

    def count(self, name: str) -> int:
        col = self._get(name)
        return col.count() if col is not None else 0


@dataclass
class MemoryStore:
    _data: dict[str, tuple[str, list[str], list[list[float]]]] = field(default_factory=dict)

    def fingerprint(self, name: str) -> str | None:
        return self._data[name][0] if name in self._data else None

    def replace(
        self, name: str, fingerprint: str, ids: list[str], vectors: list[list[float]], documents: list[str]
    ) -> None:
        self._data[name] = (fingerprint, list(ids), [list(v) for v in vectors])

    def query(self, name: str, vector: list[float], k: int) -> list[Hit]:
        if name not in self._data:
            return []
        _, ids, vecs = self._data[name]

        def cos(a: list[float], b: list[float]) -> float:
            na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
            return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb) if na and nb else 0.0

        scored = sorted(((cos(vector, v), i) for i, v in zip(ids, vecs, strict=True)), key=lambda t: (-t[0], t[1]))
        return [Hit(i, s) for s, i in scored[:k]]

    def count(self, name: str) -> int:
        return len(self._data[name][1]) if name in self._data else 0
