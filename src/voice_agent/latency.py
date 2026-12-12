"""Đo độ trễ tự động giữa UserStoppedSpeakingFrame và BotStartedSpeakingFrame."""

from __future__ import annotations

import glob
import math
import time
from collections.abc import Callable
from pathlib import Path

from pipecat.frames.frames import BotStartedSpeakingFrame, UserStoppedSpeakingFrame
from pipecat.observers.base_observer import BaseObserver, FramePushed

from .transcript import TranscriptLogger, read_transcript


class TurnLatencyObserver(BaseObserver):
    """Ghi latency (giây) từ lúc người dùng ngừng nói đến lúc bot bắt đầu nói vào transcript."""

    def __init__(
        self,
        transcript: TranscriptLogger,
        clock: Callable[[], float] = time.monotonic,
        **kwargs: object,
    ) -> None:
        super().__init__(**kwargs)
        self._transcript = transcript
        self._clock = clock
        self._user_stopped_at: float | None = None
        self._seen_frame_ids: set[int] = set()

    async def on_push_frame(self, data: FramePushed) -> None:
        frame = data.frame
        frame_id = getattr(frame, "id", id(frame))
        if frame_id in self._seen_frame_ids:
            return
        if isinstance(frame, UserStoppedSpeakingFrame):
            self._seen_frame_ids.add(frame_id)
            self._user_stopped_at = self._clock()
        elif isinstance(frame, BotStartedSpeakingFrame):
            self._seen_frame_ids.add(frame_id)
            if self._user_stopped_at is None:
                return
            latency_s = round(max(0.0, self._clock() - self._user_stopped_at), 3)
            self._user_stopped_at = None
            self._transcript.write("latency", f"{latency_s:.3f}s", latency_s=latency_s)


def extract_latencies(paths: list[Path]) -> list[float]:
    """Đọc danh sách giá trị ``latency_s`` từ một hoặc nhiều file transcript JSONL."""
    values: list[float] = []
    for path in paths:
        for row in read_transcript(path):
            if row.get("role") == "latency" and isinstance(row.get("latency_s"), (int, float)):
                values.append(float(row["latency_s"]))
    return values


def summarize_latencies(values: list[float]) -> tuple[int, float, float]:
    """Trả về ``(số_lượt, trung_bình, p90)``."""
    if not values:
        raise ValueError("Không tìm thấy dữ liệu latency trong transcript.")
    ordered = sorted(values)
    mean = sum(ordered) / len(ordered)
    idx = max(0, math.ceil(0.9 * len(ordered)) - 1)
    return len(ordered), mean, ordered[idx]


def expand_paths(patterns: list[str]) -> list[Path]:
    """Mở rộng glob (hữu ích trên Windows khi shell không tự expand ``*``)."""
    paths: list[Path] = []
    for raw in patterns:
        matched = sorted(glob.glob(raw))
        if matched:
            paths.extend(Path(p) for p in matched)
        else:
            p = Path(raw)
            if p.exists():
                paths.append(p)
    return paths
