"""Edge TTS service miễn phí (không cần API key), hỗ trợ tiếng Việt tốt."""

from __future__ import annotations

import io
from collections.abc import AsyncGenerator

import av
import edge_tts
from pipecat.frames.frames import Frame, TTSAudioRawFrame, TTSStartedFrame, TTSStoppedFrame
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService


def _speed_to_rate(speed: float) -> str:
    pct = round((speed - 1.0) * 100)
    return f"{pct:+d}%"


def _decode_mp3_to_pcm(mp3_bytes: bytes, sample_rate: int = 24000) -> bytes:
    """Giải mã MP3 từ edge-tts sang PCM s16le mono."""
    if not mp3_bytes:
        return b""
    resampler = av.AudioResampler(format="s16", layout="mono", rate=sample_rate)
    pcm = bytearray()
    with av.open(io.BytesIO(mp3_bytes), format="mp3") as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                pcm.extend(bytes(out.planes[0]))
    return bytes(pcm)


class EdgeTTSService(TTSService):
    """TTSService dùng ``edge-tts`` của Microsoft Edge (miễn phí, không cần API key)."""

    def __init__(
        self,
        *,
        voice: str = "vi-VN-HoaiMyNeural",
        speed: float = 1.0,
        sample_rate: int = 24000,
        **kwargs: object,
    ) -> None:
        super().__init__(
            sample_rate=sample_rate,
            settings=TTSSettings(voice=voice),
            **kwargs,
        )
        self._voice = voice or "vi-VN-HoaiMyNeural"
        self._rate = _speed_to_rate(speed)
        self._sample_rate = sample_rate

    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame | None, None]:
        yield TTSStartedFrame(context_id=context_id)
        # Edge TTS thỉnh thoảng đóng kết nối trước khi gửi audio: timeout ngắn + thử lại nhanh.
        mp3_buf = bytearray()
        for _attempt in range(3):
            communicate = edge_tts.Communicate(
                text, voice=self._voice, rate=self._rate, connect_timeout=5, receive_timeout=8
            )
            try:
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        mp3_buf.extend(chunk["data"])
            except Exception:  # noqa: BLE001
                mp3_buf.clear()
                continue
            if mp3_buf:
                break
        pcm = _decode_mp3_to_pcm(bytes(mp3_buf), sample_rate=self._sample_rate)
        if pcm:
            yield TTSAudioRawFrame(
                audio=pcm,
                sample_rate=self._sample_rate,
                num_channels=1,
                context_id=context_id,
            )
        yield TTSStoppedFrame(context_id=context_id)
