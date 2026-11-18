"""Dựng index vector cho kho quy chế của pack: tách đoạn, embed bằng model cục bộ, ghi vào Chroma.

    python scripts/build_policy_index.py                         # pack đang dùng (PACK_PATH), Chroma ở data/chroma
    python scripts/build_policy_index.py packs/bo07.yaml --force # dựng lại dù nội dung không đổi
    python scripts/build_policy_index.py --check                 # chỉ báo index còn khớp kho không

Đoạn văn: mỗi mục `## [MÃ] Tiêu đề` trong file `policy_corpus` của pack là một đoạn, cộng các đoạn sinh từ cấu hình pack
(`src/services/policy.py`). Chạy lại an toàn: nội dung và model không đổi thì giữ index cũ.

Model `intfloat/multilingual-e5-small` chạy trên máy (fastembed, ONNX); lần đầu tải model về `data/models`. Không gửi
văn bản ra dịch vụ ngoài. Màn hình chỉ in mã đoạn và số đếm, không in nội dung (văn bản nội bộ có thể ở data/policies).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.packs.loader import load_pack  # noqa: E402
from src.services import policy, policy_index  # noqa: E402
from src.services.embeddings import MODEL_NAME, get_embedder  # noqa: E402
from src.services.vector_store import ChromaStore, default_chroma_dir  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pack", nargs="?", default=os.environ.get("PACK_PATH", "packs/truong-thcs.yaml"))
    ap.add_argument("--chroma-dir", default=None, help="mặc định CHROMA_PERSIST_DIR hoặc data/chroma")
    ap.add_argument("--force", action="store_true", help="dựng lại dù nội dung không đổi")
    ap.add_argument("--check", action="store_true", help="chỉ kiểm tra, không ghi")
    args = ap.parse_args(argv)

    pack = load_pack(args.pack)
    missing = [d.path for d in pack.policy_corpus if not (ROOT / d.path).is_file()]
    snippets = policy.corpus(pack)
    by_kind: dict[str, int] = {}
    for s in snippets:
        by_kind[s.kind] = by_kind.get(s.kind, 0) + 1
    print(f"Pack {pack.pack_id}: {len(snippets)} đoạn ({', '.join(f'{k} {v}' for k, v in sorted(by_kind.items()))})")
    for path in missing:
        print(f"  cảnh báo: chưa có file {path} (bỏ qua)")

    embedder = get_embedder(allow_download=True)  # chỉ script này tải model
    if embedder is None:
        print(f"Không nạp được embedding {MODEL_NAME} (xem log). Trợ lý vẫn chạy bằng tìm từ khóa.")
        return 1
    chroma_dir = Path(args.chroma_dir) if args.chroma_dir else default_chroma_dir()
    store = ChromaStore(chroma_dir)
    name = policy_index.collection_name(pack)
    if args.check:
        ok = store.fingerprint(name) == policy_index.fingerprint(embedder, snippets)
        print(f"Index {name} ở {chroma_dir}: {'khớp kho' if ok else 'CHƯA DỰNG HOẶC ĐÃ CŨ'} ({store.count(name)} đoạn)")
        return 0 if ok else 1
    started = time.perf_counter()
    result = policy_index.build(pack, embedder, store, force=args.force)
    verb = "Đã dựng" if result.rebuilt else "Không đổi, giữ"
    print(f"{verb} index {result.collection}: {result.passages} đoạn, model {embedder.name}, "
          f"{time.perf_counter() - started:.1f} giây, ở {chroma_dir}")  # fmt: skip
    print("Mã đoạn: " + ", ".join(s.id for s in snippets))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
