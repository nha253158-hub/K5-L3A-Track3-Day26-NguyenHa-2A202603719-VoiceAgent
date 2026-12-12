"""Retrieval bằng embedding (bài nâng cao A), giữ nguyên interface ``KnowledgeBase.search``.

Vector của từng mục được cache ra file JSON (khoá = sha256 của model + nội dung), nên chỉ gọi
API cho mục mới hoặc đã sửa. Nếu gọi embedding lỗi (mất mạng, hết quota) thì tự động quay về
tìm kiếm từ khoá, agent vẫn trả lời được.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Sequence
from pathlib import Path

from loguru import logger

from .config import PROJECT_ROOT, AgentConfig
from .knowledge import Entry, Hit, KnowledgeBase, parse_markdown

Embedder = Callable[[Sequence[str]], list[list[float]]]

DEFAULT_CACHE = PROJECT_ROOT / ".cache" / "embeddings.json"
_QUERY_CACHE_MAX = 256


def _key(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\n{text}".encode()).hexdigest()


def _unit(vec: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def openai_embedder(api_key: str, base_url: str, model: str) -> Embedder:
    """Embedder dùng SDK OpenAI; ``base_url`` trỏ tới OpenRouter nếu đang dùng key OpenRouter."""
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url or None, timeout=8.0, max_retries=1)

    def embed(texts: Sequence[str]) -> list[list[float]]:
        resp = client.embeddings.create(model=model, input=list(texts))
        return [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]

    return embed


class EmbeddingKnowledgeBase(KnowledgeBase):
    def __init__(
        self,
        entries: list[Entry],
        embed: Embedder,
        *,
        model: str,
        cache_path: Path | None = None,
        fallback_min_score: float = 0.2,
    ):
        super().__init__(entries)
        self._embed = embed
        self._model = model
        self._cache_path = cache_path
        self._fallback_min_score = fallback_min_score
        self._cache: dict[str, list[float]] = self._load_cache()
        self._query_cache: dict[str, list[float]] = {}
        self._vectors = self._embed_entries()

    # ------------------------------------------------------------------ cache
    def _load_cache(self) -> dict[str, list[float]]:
        if not self._cache_path or not self._cache_path.is_file():
            return {}
        try:
            data = json.loads(self._cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_cache(self) -> None:
        if not self._cache_path:
            return
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            self._cache_path.write_text(json.dumps(self._cache), encoding="utf-8")
        except OSError as exc:
            logger.warning("Không ghi được cache embedding: {}", exc)

    def _embed_entries(self) -> list[list[float]]:
        texts = [f"{e.question}\n{e.answer}" for e in self.entries]
        keys = [_key(self._model, t) for t in texts]
        missing = [i for i, k in enumerate(keys) if k not in self._cache]
        if missing:
            vectors = self._embed([texts[i] for i in missing])
            for i, vec in zip(missing, vectors, strict=True):
                self._cache[keys[i]] = _unit(vec)
            self._save_cache()
        return [self._cache[k] for k in keys]

    # ----------------------------------------------------------------- search
    def _query_vector(self, query: str) -> list[float]:
        cached = self._query_cache.get(query)
        if cached is None:
            cached = _unit(self._embed([query])[0])
            if len(self._query_cache) >= _QUERY_CACHE_MAX:
                self._query_cache.clear()
            self._query_cache[query] = cached
        return cached

    def search(self, query: str, top_k: int = 3, min_score: float = 0.0) -> list[Hit]:
        """Điểm là cosine similarity giữa câu hỏi và (heading + câu trả lời) của mục."""
        query = (query or "").strip()
        if not query:
            return []
        try:
            qvec = self._query_vector(query)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Embedding lỗi ({}), quay về tìm kiếm từ khoá", exc)
            return super().search(query, top_k=top_k, min_score=self._fallback_min_score)
        ranked = [
            Hit(entry, score)
            for entry, vec in zip(self.entries, self._vectors, strict=True)
            if (score := _dot(qvec, vec)) >= min_score
        ]
        ranked.sort(key=lambda h: h.score, reverse=True)
        return ranked[:top_k]


def build_knowledge_base(cfg: AgentConfig) -> KnowledgeBase:
    """Chọn retriever theo ``KB_RETRIEVER``; lỗi khi khởi tạo embedding thì dùng từ khoá."""
    entries = parse_markdown(cfg.knowledge_path.read_text(encoding="utf-8"))
    if cfg.kb_retriever != "embedding":
        return KnowledgeBase(entries)
    try:
        embed = openai_embedder(cfg.api_key("openai"), cfg.llm_base_url, cfg.embedding_model)
        return EmbeddingKnowledgeBase(
            entries,
            embed,
            model=cfg.embedding_model,
            cache_path=DEFAULT_CACHE,
            fallback_min_score=cfg.kb_min_score,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Không khởi tạo được embedding ({}), dùng tìm kiếm từ khoá", exc)
        return KnowledgeBase(entries)
