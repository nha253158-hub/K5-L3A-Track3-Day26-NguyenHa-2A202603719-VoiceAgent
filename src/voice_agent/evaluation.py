"""Đánh giá offline phần retrieval (không cần API key, không cần mic).

File eval/questions.json::

    [
      {"question": "độ trễ là gì", "expect": "Độ trễ (latency) trong voice agent là gì?"},
      {"question": "giá vàng hôm nay", "expect": null}
    ]

``expect`` là heading "## ..." mong đợi trong knowledge base, hoặc ``null`` nếu câu hỏi
nằm ngoài tài liệu (agent phải từ chối, không bịa).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .config import AgentConfig
from .knowledge import KnowledgeBase


@dataclass(frozen=True)
class EvalCase:
    question: str
    expect: str | None


@dataclass(frozen=True)
class EvalResult:
    case: EvalCase
    got: str | None
    score: float

    @property
    def passed(self) -> bool:
        return self.got == self.case.expect


def load_cases(path: Path) -> list[EvalCase]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{path}: phải là JSON list")
    cases = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict) or not str(item.get("question", "")).strip():
            raise ValueError(f"{path}[{i}]: cần field 'question' không rỗng")
        if "expect" not in item:
            raise ValueError(f"{path}[{i}]: cần field 'expect' (heading hoặc null)")
        cases.append(EvalCase(question=item["question"], expect=item["expect"]))
    return cases


def run_eval(kb: KnowledgeBase, cfg: AgentConfig, cases: list[EvalCase]) -> list[EvalResult]:
    results = []
    for case in cases:
        hits = kb.search(case.question, top_k=1, min_score=cfg.kb_threshold)
        got = hits[0].entry.question if hits else None
        results.append(EvalResult(case, got, hits[0].score if hits else 0.0))
    return results


def accuracy(results: list[EvalResult]) -> float:
    return sum(r.passed for r in results) / len(results) if results else 0.0
