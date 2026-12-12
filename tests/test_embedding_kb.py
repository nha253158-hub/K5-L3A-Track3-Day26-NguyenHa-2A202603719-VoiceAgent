from __future__ import annotations

from pathlib import Path

import pytest

from voice_agent.config import load_config
from voice_agent.embedding_kb import EmbeddingKnowledgeBase, build_knowledge_base
from voice_agent.knowledge import parse_markdown

KB_TEXT = """## Giờ đóng cổng?
Cổng đóng lúc 23 giờ.

## Wifi là gì?
Mạng wifi tên KTX.
"""

# Vector giả theo chủ đề: [cổng, wifi]. Câu có "khóa" hoặc "cổng" → trục 0; "mạng" → trục 1.
VOCAB = {"cổng": 0, "khóa": 0, "giờ": 0, "wifi": 1, "mạng": 1}


class FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, texts):
        self.calls.append(list(texts))
        out = []
        for t in texts:
            vec = [0.0, 0.0]
            for word, axis in VOCAB.items():
                if word in t.lower():
                    vec[axis] += 1.0
            out.append(vec)
        return out


def make_kb(embed, cache: Path | None = None, **kw):
    return EmbeddingKnowledgeBase(
        parse_markdown(KB_TEXT), embed, model="fake", cache_path=cache, **kw
    )


def test_search_uses_meaning_not_keywords():
    kb = make_kb(FakeEmbedder())
    hits = kb.search("cổng bị khóa không", top_k=1, min_score=0.4)
    assert hits[0].entry.question == "Giờ đóng cổng?"
    assert 0.99 <= hits[0].score <= 1.0


def test_below_threshold_returns_nothing():
    kb = make_kb(FakeEmbedder())
    assert kb.search("giá vàng hôm nay", top_k=3, min_score=0.4) == []


def test_empty_query():
    assert make_kb(FakeEmbedder()).search("   ") == []


def test_cache_avoids_second_api_call(tmp_path: Path):
    cache = tmp_path / "emb.json"
    first = FakeEmbedder()
    make_kb(first, cache)
    assert len(first.calls) == 1 and len(first.calls[0]) == 2
    second = FakeEmbedder()
    make_kb(second, cache)
    assert second.calls == []


def test_falls_back_to_keyword_when_embedding_fails():
    class Flaky(FakeEmbedder):
        def __call__(self, texts):
            if len(self.calls) >= 1:
                raise ConnectionError("mất mạng")
            return super().__call__(texts)

    kb = make_kb(Flaky(), fallback_min_score=0.2)
    hits = kb.search("giờ đóng cổng", top_k=1, min_score=0.4)
    assert hits and hits[0].entry.question == "Giờ đóng cổng?"


def test_query_vector_is_cached():
    embed = FakeEmbedder()
    kb = make_kb(embed)
    kb.search("cổng khóa")
    kb.search("cổng khóa")
    assert len(embed.calls) == 2  # 1 lần cho mục, 1 lần cho câu hỏi


def test_build_defaults_to_keyword(base_env):
    from voice_agent.knowledge import KnowledgeBase

    kb = build_knowledge_base(load_config(base_env))
    assert type(kb) is KnowledgeBase


def test_build_embedding_falls_back_when_init_fails(base_env, monkeypatch):
    import voice_agent.embedding_kb as mod

    def boom(*a, **k):
        raise RuntimeError("không có mạng")

    monkeypatch.setattr(mod, "openai_embedder", boom)
    cfg = load_config({**base_env, "KB_RETRIEVER": "embedding"})
    assert type(build_knowledge_base(cfg)).__name__ == "KnowledgeBase"


def test_config_threshold_follows_retriever(base_env):
    assert load_config(base_env).kb_threshold == 0.2
    cfg = load_config({**base_env, "KB_RETRIEVER": "embedding", "KB_EMBED_MIN_SCORE": "0.5"})
    assert cfg.kb_threshold == 0.5


def test_invalid_retriever_rejected(base_env):
    cfg = load_config({**base_env, "KB_RETRIEVER": "bm25"})
    with pytest.raises(Exception, match="KB_RETRIEVER"):
        cfg.validate()
