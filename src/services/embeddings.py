"""E5 cần tiền tố: câu hỏi là "query: ...", đoạn văn là "passage: ..."."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import threading
from pathlib import Path
from typing import Protocol

from src.services.timetable_import import fold
from src.services.vector_store import setting

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
MODEL_NAME = "intfloat/multilingual-e5-small"
DIM = 384


class Embedder(Protocol):
    name: str
    dim: int

    def passages(self, texts: list[str]) -> list[list[float]]: ...

    def query(self, text: str) -> list[float]: ...


class E5FastEmbed:
    dim = DIM

    def __init__(self, cache_dir: str | os.PathLike[str] | None = None, *, allow_download: bool = False) -> None:
        import fastembed
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType

        # fastembed 0.9 chỉ có sẵn bản e5-large: đăng ký e5-small từ file ONNX chính chủ trong repo HF (onnx/model.onnx),
        # mean pooling + chuẩn hóa L2 như cấu hình sentence-transformers của model (1_Pooling/config.json).
        if not any(m["model"] == MODEL_NAME for m in TextEmbedding.list_supported_models()):
            TextEmbedding.add_custom_model(
                model=MODEL_NAME,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=MODEL_NAME),
                dim=DIM,
                model_file="onnx/model.onnx",
                license="mit",
                size_in_gb=0.47,
            )
        self.name = f"{MODEL_NAME}@fastembed-{fastembed.__version__}"
        raw = Path(cache_dir or setting("EMBEDDING_CACHE_DIR", "embedding_cache_dir", "data/models"))
        cache = raw if raw.is_absolute() else ROOT / raw
        self._model = TextEmbedding(model_name=MODEL_NAME, cache_dir=str(cache), local_files_only=not allow_download)

    def passages(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.embed([f"passage: {t}" for t in texts])]

    def query(self, text: str) -> list[float]:
        return next(iter(self._model.embed([f"query: {text}"]))).tolist()


class HashEmbedder:
    name = "hash-bow-v1"

    def __init__(self, dim: int = DIM) -> None:
        self.dim = dim

    def _vec(self, text: str) -> list[float]:
        words = [w for w in fold(text).split() if len(w) > 1]
        v = [0.0] * self.dim
        for tok in [*words, *(f"{a}_{b}" for a, b in zip(words, words[1:], strict=False))]:
            h = int.from_bytes(hashlib.blake2b(tok.encode(), digest_size=8).digest(), "big")
            v[h % self.dim] += 1.0 if (h >> 32) & 1 else -1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def passages(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def query(self, text: str) -> list[float]:
        return self._vec(text)


_EMBEDDERS: dict[str, Embedder] = {}
_EMBED_LOCK = threading.Lock()


def get_embedder(backend: str | None = None, *, allow_download: bool = False) -> Embedder | None:
    kind = (backend or setting("EMBEDDING_BACKEND", "embedding_backend", "fastembed")).strip().lower()
    if kind == "off":
        return None
    if kind == "hash":
        return HashEmbedder()
    if kind != "fastembed":
        log.warning("EMBEDDING_BACKEND=%r không hỗ trợ, dùng tìm từ khóa", kind)
        return None
    with _EMBED_LOCK:
        if kind in _EMBEDDERS:
            return _EMBEDDERS[kind]
        try:
            embedder = E5FastEmbed(allow_download=allow_download)
        except Exception as exc:
            log.warning("Không nạp được embedding %s (%s): dùng tìm từ khóa", MODEL_NAME, exc)
            return None
        _EMBEDDERS[kind] = embedder
        return embedder


def clear_cache() -> None:
    with _EMBED_LOCK:
        _EMBEDDERS.clear()
