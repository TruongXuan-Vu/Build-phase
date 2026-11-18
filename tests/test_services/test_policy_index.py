"""RAG quy chế: kho có nguồn, đối chiếu nguyên văn, dựng index chạy lại an toàn, tìm lai, rơi về từ khóa.

Không tải model: dùng HashEmbedder (tất định) và MemoryStore; Chroma thật chỉ thử khi đã cài chromadb, ghi vào tmp_path.
"""

from __future__ import annotations

import dataclasses

import pytest

from src.packs.loader import load_pack
from src.services import embeddings, policy, policy_index
from src.services.embeddings import HashEmbedder
from src.services.vector_store import MemoryStore

PACK = "packs/truong-thcs.yaml"


@pytest.fixture(scope="module")
def pack():
    return load_pack(PACK)


def test_corpus_has_pack_rules_verbatim_law_and_team_notes(pack):
    kinds = {s.id: s.kind for s in policy.corpus(pack)}
    assert kinds["PACK-COORDINATION"] == "pack"
    assert kinds["BLLD-113-1"] == kinds["BLLD-115-1"] == kinds["TT05-7-3A"] == kinds["TT05-5-1A"] == "verbatim"
    assert kinds["TRUONG-DIEU-PHOI"] == kinds["TRUONG-DINH-MUC"] == "note"
    law = policy.by_id(pack, "TT05-7-3A")
    assert "trung học cơ sở là 19 tiết" in law.quote and law.source_url.startswith("https://")


def test_quote_is_verified_only_when_verbatim_and_exact(pack):
    law = policy.by_id(pack, "BLLD-113-1")
    assert policy.verify_quote(pack, law.id, law.quote)
    assert policy.verify_quote(pack, law.id, "12 ngày làm việc đối với   người làm công việc trong điều kiện bình thường")
    assert not policy.verify_quote(pack, law.id, "12 ngày làm việc đối với mọi người")  # sửa chữ: không khớp
    assert not policy.verify_quote(pack, law.id, "")
    note = policy.by_id(pack, "TRUONG-DIEU-PHOI")
    assert not policy.verify_quote(pack, note.id, note.quote)  # ghi chép của nhóm: luôn chưa đối chiếu
    own = policy.by_id(pack, "PACK-LEAVE-ANNUAL")
    assert policy.cite(pack, own)["verified"] is True
    assert not policy.verify_quote(pack, "KHONG-CO", "bất kỳ")


def test_build_is_idempotent_and_rebuilds_when_content_or_model_changes(pack):
    store, emb = MemoryStore(), HashEmbedder()
    first = policy_index.build(pack, emb, store)
    assert first.rebuilt and first.passages == len(policy.corpus(pack)) == store.count(first.collection)
    assert policy_index.build(pack, emb, store).rebuilt is False
    assert policy_index.build(pack, emb, store, force=True).rebuilt is True
    other = HashEmbedder(dim=64)
    other.name = "hash-khac"
    assert policy_index.build(pack, other, store).rebuilt is True  # đổi model: dựng lại


def test_stale_index_is_never_used(pack):
    store, emb = MemoryStore(), HashEmbedder()
    policy_index.build(pack, emb, store)
    index = policy_index.PolicyIndex(emb, store)
    assert index.is_current(pack)
    changed = pack.model_copy(update={"name": pack.name + " (sửa)"})  # văn bản sinh từ pack đổi theo
    assert index.search(changed, "Ai duyệt đơn nghỉ?") is None


def test_hybrid_search_finds_labelled_sources(pack):
    store, emb = MemoryStore(), HashEmbedder()
    policy_index.build(pack, emb, store)
    index = policy_index.PolicyIndex(emb, store, min_similarity=0.9, keyword_floor=0.0)  # ngưỡng cho embedder giả
    ids = [s.id for s in index.search(pack, "Định mức tiết dạy của giáo viên trung học cơ sở là bao nhiêu tiết?", 3)]
    assert "TT05-7-3A" in ids
    ids = [s.id for s in index.search(pack, "Người lao động được nghỉ hằng năm bao nhiêu ngày?", 3)]
    assert "BLLD-113-1" in ids
    assert index.search(pack, "   ", 3) == []
    assert index.search(pack, "Thời tiết hôm nay thế nào?", 3) == []  # một từ trùng sau bỏ dấu là chưa đủ


def test_default_thresholds_reject_weak_matches(pack):
    store, emb = MemoryStore(), HashEmbedder()
    policy_index.build(pack, emb, store)
    assert policy_index.PolicyIndex(emb, store).search(pack, "Cách nấu phở bò", 3) == []


@pytest.mark.parametrize("question", ["Thời tiết hôm nay thế nào?", "Cách nấu phở bò", "Giá vàng hôm nay"])
def test_keyword_search_needs_more_than_one_shared_word(pack, question):
    assert policy.keyword_search(pack, question) == []


def test_search_uses_active_index_and_falls_back_to_keywords(pack, monkeypatch):
    calls = []

    class Fake:
        def search(self, p, q, k):
            calls.append(q)
            return [policy.by_id(p, "TT05-5-1A")]

    monkeypatch.setattr(policy_index, "active_index", lambda: Fake())
    assert [s.id for s in policy.search(pack, "bất kỳ")] == ["TT05-5-1A"] and calls == ["bất kỳ"]

    class Stale:
        def search(self, p, q, k):
            return None

    monkeypatch.setattr(policy_index, "active_index", lambda: Stale())
    assert policy.search(pack, "Ai duyệt đơn nghỉ?")[0].id == "PACK-APPROVAL"

    class Broken:
        def search(self, p, q, k):
            raise RuntimeError("model hỏng")

    monkeypatch.setattr(policy_index, "active_index", lambda: Broken())
    assert policy.search(pack, "Ai duyệt đơn nghỉ?")[0].id == "PACK-APPROVAL"


def test_modes_and_embedder_selection(monkeypatch, tmp_path):
    assert policy_index.mode() == "keyword" and policy_index.active_index() is None  # tests/conftest.py đặt cứng
    monkeypatch.setenv("POLICY_SEARCH", "auto")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chua-co"))
    assert policy_index.active_index() is None  # chưa build: không mở Chroma, không nạp model
    assert embeddings.get_embedder("off") is None
    assert isinstance(embeddings.get_embedder("hash"), HashEmbedder)
    assert embeddings.get_embedder("khong-ho-tro") is None
    assert embeddings.MODEL_NAME == "intfloat/multilingual-e5-small" and embeddings.DIM == 384


def test_chroma_store_roundtrip(pack, tmp_path):
    pytest.importorskip("chromadb")
    from src.services.vector_store import ChromaStore

    emb = HashEmbedder()
    store = ChromaStore(tmp_path / "chroma")
    assert policy_index.build(pack, emb, store).rebuilt
    again = ChromaStore(tmp_path / "chroma")  # mở lại từ đĩa
    assert policy_index.build(pack, emb, again).rebuilt is False
    index = policy_index.PolicyIndex(emb, again, min_similarity=0.9, keyword_floor=0.0)
    assert "TT05-7-3A" in [s.id for s in index.search(pack, "định mức tiết dạy trung học cơ sở", 3)]


def test_snippet_is_frozen_with_source_fields():
    s = policy.PolicySnippet("X", "Nguồn", "Tiêu đề", "Nội dung")
    assert (s.kind, s.source_url, s.quote, s.verifiable) == ("pack", None, "Nội dung", True)
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.text = "khác"  # type: ignore[misc]


def test_a_failed_embedder_load_is_not_cached_and_requests_never_download(monkeypatch):
    calls: list[bool] = []

    class Flaky:
        name = "flaky"

        def __init__(self, *, allow_download=False):
            calls.append(allow_download)
            if len(calls) == 1:
                raise RuntimeError("chưa có model trong cache")

    embeddings.clear_cache()
    monkeypatch.setattr(embeddings, "E5FastEmbed", Flaky)
    try:
        assert embeddings.get_embedder("fastembed") is None  # lần đầu lỗi: rơi về từ khóa
        first = embeddings.get_embedder("fastembed")  # lần sau thử lại, không kẹt ở None
        assert isinstance(first, Flaky) and embeddings.get_embedder("fastembed") is first  # nạp được thì cache
        assert calls == [False, False]  # trong request không bao giờ tải model
    finally:
        embeddings.clear_cache()


def test_a_failed_index_open_is_not_cached(monkeypatch, tmp_path):
    state = {"embedder": None}
    monkeypatch.setattr(policy_index, "get_embedder", lambda: state["embedder"])
    policy_index.clear_cache()
    try:
        assert policy_index._open(str(tmp_path), False) is None
        state["embedder"] = HashEmbedder()
        index = policy_index._open(str(tmp_path), False)
        if index is not None:  # có chromadb: mở được ngay ở lần sau, không phải khởi động lại
            assert policy_index._open(str(tmp_path), False) is index
    finally:
        policy_index.clear_cache()


async def test_tools_run_off_the_event_loop(monkeypatch):
    import threading

    from src.agents.nodes import act_node

    seen: list[bool] = []

    def fake_run_tool(state, config, name, args):
        seen.append(threading.current_thread() is threading.main_thread())
        return {"tool_trace": [{"output": "x"}]}

    monkeypatch.setattr(act_node, "run_tool", fake_run_tool)
    monkeypatch.setitem(act_node.TOOL_REGISTRY, "fake_tool", object())
    await act_node.act_node({"last_decision": {"tool_name": "fake_tool", "tool_args": {}}})
    assert seen == [False]
