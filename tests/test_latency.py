"""Unit test cho bộ đo latency tự động (Advanced C)."""

from __future__ import annotations

from pipecat.frames.frames import BotStartedSpeakingFrame, UserStoppedSpeakingFrame
from pipecat.observers.base_observer import FramePushed
from pipecat.processors.frame_processor import FrameDirection

from voice_agent.cli import main as cli_main
from voice_agent.latency import TurnLatencyObserver, extract_latencies, summarize_latencies
from voice_agent.transcript import TranscriptLogger, read_transcript


async def test_turn_latency_observer_records_turn_and_deduplicates(tmp_path):
    ticks = iter([10.0, 11.45])
    log = TranscriptLogger("lat1", log_dir=tmp_path)
    observer = TurnLatencyObserver(log, clock=lambda: next(ticks))

    user_frame = UserStoppedSpeakingFrame()
    bot_frame = BotStartedSpeakingFrame()

    # Đẩy lặp cùng frame (nhiều processor trong pipeline) chỉ được ghi 1 lần.
    await observer.on_push_frame(
        FramePushed(
            source=None,
            destination=None,
            frame=user_frame,
            direction=FrameDirection.DOWNSTREAM,
            timestamp=0,
        )
    )
    await observer.on_push_frame(
        FramePushed(
            source=None,
            destination=None,
            frame=user_frame,
            direction=FrameDirection.DOWNSTREAM,
            timestamp=0,
        )
    )
    await observer.on_push_frame(
        FramePushed(
            source=None,
            destination=None,
            frame=bot_frame,
            direction=FrameDirection.DOWNSTREAM,
            timestamp=0,
        )
    )
    await observer.on_push_frame(
        FramePushed(
            source=None,
            destination=None,
            frame=bot_frame,
            direction=FrameDirection.DOWNSTREAM,
            timestamp=0,
        )
    )

    rows = read_transcript(log.path)
    assert len(rows) == 1
    assert rows[0]["role"] == "latency"
    assert rows[0]["latency_s"] == 1.45


async def test_turn_latency_observer_ignores_greeting_before_user_speaks(tmp_path):
    log = TranscriptLogger("lat2", log_dir=tmp_path)
    observer = TurnLatencyObserver(log, clock=lambda: 5.0)
    await observer.on_push_frame(
        FramePushed(
            source=None,
            destination=None,
            frame=BotStartedSpeakingFrame(),
            direction=FrameDirection.DOWNSTREAM,
            timestamp=0,
        )
    )
    assert not log.path.exists()


def test_summarize_and_cli_latency(tmp_path, capsys):
    log = TranscriptLogger("lat3", log_dir=tmp_path)
    for val in (1.0, 1.2, 1.5, 2.0, 2.5):
        log.write("latency", f"{val:.3f}s", latency_s=val)

    values = extract_latencies([log.path])
    count, mean, p90 = summarize_latencies(values)
    assert count == 5
    assert abs(mean - 1.64) < 1e-6
    assert p90 == 2.5

    rc = cli_main(["latency", str(tmp_path / "transcript-*.jsonl")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Trung bình: 1.640s" in out
    assert "P90: 2.500s" in out
