"""Index vector cho kho quy chế (`src/services/policy.py`): dựng, kiểm tra còn khớp, tìm lai (ngữ nghĩa + từ khóa).

Một collection mỗi pack (`policy_<pack_id>`). `fingerprint` = băm(tên embedder, mã, nguồn và nội dung từng đoạn): kho đổi
(sửa pack, thêm văn bản) mà chưa build lại thì index bị coi là cũ và `search` trả None để policy.py dùng từ khóa, không
bao giờ trích đoạn đã bị sửa.

Chọn chế độ bằng `POLICY_SEARCH`:
- `auto` (mặc định): dùng index nếu thư mục Chroma đã có, embedder nạp được và index khớp kho; không thì từ khóa.
- `vector`: như auto nhưng ghi cảnh báo khi phải rơi về từ khóa.
- `keyword`: luôn tìm từ khóa (test đặt chế độ này để không nạp model).
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
from dataclasses import dataclass

from src.packs.models import Pack
from src.services import policy
from src.services.embeddings import Embedder, get_embedder
from src.services.vector_store import VectorStore, default_chroma_dir, setting

log = logging.getLogger(__name__)

# e5-small cho độ giống cosine khá cao cả với câu không liên quan (đo trên kho này: 0.78 đến 0.81), câu đúng chủ đề
# thường từ 0.85. Luật nhận một đoạn:
# - độ giống >= MIN_SIMILARITY; hoặc
# - độ giống >= KEYWORD_FLOOR VÀ điểm từ khóa >= MIN_KEYWORD_SCORE. Một từ chung là chưa đủ vì bỏ dấu làm trùng nghĩa
#   ("thời tiết" và "tiết dạy", "bò" và "bố trí").
MIN_SIMILARITY = float(os.environ.get("POLICY_MIN_SIMILARITY", "0.83"))
KEYWORD_FLOOR = 0.80
MIN_KEYWORD_SCORE = policy.MIN_KEYWORD_SCORE
KEYWORD_WEIGHT = 0.02  # mỗi điểm từ khóa cộng vào độ giống, để câu hỏi chứa đúng thuật ngữ được ưu tiên


def collection_name(pack: Pack) -> str:
    return "policy_" + re.sub(r"[^a-zA-Z0-9_-]", "_", pack.pack_id)[:50]


def fingerprint(embedder: Embedder, snippets: list[policy.PolicySnippet]) -> str:
    h = hashlib.sha256(embedder.name.encode())
    for s in snippets:
        h.update(f"\x1e{s.id}\x1f{s.source}\x1f{s.kind}\x1f{s.source_url}\x1f{s.title}\x1f{s.text}".encode())
    return h.hexdigest()


def passage_text(s: policy.PolicySnippet) -> str:
    return f"{s.title}. {s.text}"


@dataclass(frozen=True)
class BuildResult:
    collection: str
    passages: int
    rebuilt: bool  # False: nội dung không đổi, giữ index cũ


def build(pack: Pack, embedder: Embedder, store: VectorStore, *, force: bool = False) -> BuildResult:
    snippets = policy.corpus(pack)
    name, fp = collection_name(pack), fingerprint(embedder, snippets)
    if not force and store.fingerprint(name) == fp:
        return BuildResult(name, store.count(name), False)
    vectors = embedder.passages([passage_text(s) for s in snippets]) if snippets else []
    store.replace(name, fp, [s.id for s in snippets], vectors, [passage_text(s) for s in snippets])
    return BuildResult(name, len(snippets), True)


@dataclass
class PolicyIndex:
    embedder: Embedder
    store: VectorStore
    warn_on_fallback: bool = False
    min_similarity: float = MIN_SIMILARITY  # ngưỡng đo cho e5-small; embedder khác (vd hash trong test) cần ngưỡng khác
    keyword_floor: float = KEYWORD_FLOOR

    def is_current(self, pack: Pack) -> bool:
        return self.store.fingerprint(collection_name(pack)) == fingerprint(self.embedder, policy.corpus(pack))

    def search(self, pack: Pack, question: str, k: int = 3) -> list[policy.PolicySnippet] | None:
        """Đoạn liên quan nhất; None nếu index chưa dựng hoặc cũ so với kho (người gọi dùng từ khóa)."""
        if not self.is_current(pack):
            if self.warn_on_fallback:
                log.warning("Index quy chế của pack %s chưa dựng hoặc đã cũ: chạy scripts/build_policy_index.py",
                            pack.pack_id)  # fmt: skip
            return None
        if not question.strip():
            return []
        kw = policy.keyword_scores(pack, question)
        hits = self.store.query(collection_name(pack), self.embedder.query(question), max(k * 3, 8))
        by_id = {s.id: (i, s) for i, s in enumerate(policy.corpus(pack))}
        scored = []
        for h in hits:
            score = kw.get(h.id, 0)
            strong = h.similarity >= self.min_similarity
            weak_ok = h.similarity >= self.keyword_floor and score >= MIN_KEYWORD_SCORE
            if h.id not in by_id or not (strong or weak_ok):
                continue
            order, snippet = by_id[h.id]
            scored.append((-(h.similarity + KEYWORD_WEIGHT * kw.get(h.id, 0)), order, snippet))
        return [s for _, _, s in sorted(scored)[:k]]


def mode() -> str:
    return setting("POLICY_SEARCH", "policy_search", "auto").strip().lower()


_INDEXES: dict[tuple[str, bool], PolicyIndex] = {}
_INDEX_LOCK = threading.Lock()


def _open(chroma_dir: str, warn: bool) -> PolicyIndex | None:
    """Mở index; chỉ nhớ khi mở được (lần lỗi không bị cache, request sau thử lại)."""
    with _INDEX_LOCK:
        if (chroma_dir, warn) in _INDEXES:
            return _INDEXES[(chroma_dir, warn)]
        embedder = get_embedder()
        if embedder is None:
            return None
        try:
            from src.services.vector_store import ChromaStore

            index = PolicyIndex(embedder, ChromaStore(chroma_dir), warn_on_fallback=warn)
        except Exception as exc:  # thiếu chromadb, thư mục hỏng
            log.warning("Không mở được Chroma ở %s (%s): dùng tìm từ khóa", chroma_dir, exc)
            return None
        _INDEXES[(chroma_dir, warn)] = index
        return index


def clear_cache() -> None:
    """Cho test và sau khi dựng lại index: quên index đã mở."""
    with _INDEX_LOCK:
        _INDEXES.clear()


def active_index() -> PolicyIndex | None:
    """Index dùng cho Trợ lý và thẻ; None = tìm từ khóa."""
    m = mode()
    if m == "keyword":
        return None
    path = default_chroma_dir()
    if not path.is_dir():
        if m == "vector":
            log.warning("POLICY_SEARCH=vector nhưng chưa có %s: chạy scripts/build_policy_index.py", path)
        return None
    return _open(str(path), m == "vector")


def status(pack: Pack) -> dict[str, object]:
    """Trạng thái tìm quy chế cho /health và log khởi động (không nạp model nếu đang ở chế độ từ khóa)."""
    index = active_index()
    if index is None:
        return {"policy_search": "keyword", "embedding_model": None}
    return {
        "policy_search": "vector" if index.is_current(pack) else "keyword (index cũ, cần build lại)",
        "embedding_model": index.embedder.name,
    }
