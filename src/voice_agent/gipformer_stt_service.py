"""STT tiếng Việt chạy local bằng Gipformer (zipformer RNN-T, ~68M tham số) qua sherpa-onnx.

Model: g-group-ai-lab/gipformer1.5-68M-rnnt (MIT). Cần: pip install sherpa-onnx sherpa-onnx-core
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path

import numpy as np
from loguru import logger
from pipecat.frames.frames import ErrorFrame, Frame, TranscriptionFrame
from pipecat.services.settings import STTSettings
from pipecat.services.stt_service import SegmentedSTTService
from pipecat.transcriptions.language import Language
from pipecat.utils.time import time_now_iso8601

DEFAULT_REPO = "g-group-ai-lab/gipformer1.5-68M-rnnt"
SAMPLE_RATE = 16000


def _download(repo: str, quantize: str) -> dict[str, str]:
    """Tải 4 file model từ Hugging Face (cache lại lần sau)."""
    from huggingface_hub import hf_hub_download

    suffix = ".int8.onnx" if quantize == "int8" else ".onnx"
    names = {
        "encoder": f"encoder{suffix}",
        "decoder": f"decoder{suffix}",
        "joiner": f"joiner{suffix}",
        "tokens": "tokens.txt",
    }
    return {k: hf_hub_download(repo_id=repo, filename=v) for k, v in names.items()}


def load_recognizer(
    repo: str = DEFAULT_REPO, model_dir: str = "", quantize: str = "int8", num_threads: int = 4
):
    import sherpa_onnx

    if model_dir:
        d = Path(model_dir)
        suffix = ".int8.onnx" if quantize == "int8" else ".onnx"
        files = {
            "encoder": str(d / f"encoder{suffix}"),
            "decoder": str(d / f"decoder{suffix}"),
            "joiner": str(d / f"joiner{suffix}"),
            "tokens": str(d / "tokens.txt"),
        }
    else:
        files = _download(repo, quantize)
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        **files,
        num_threads=num_threads,
        sample_rate=SAMPLE_RATE,
        feature_dim=80,
        decoding_method="greedy_search",  # nhanh hơn modified_beam_search trên CPU
    )


class GipformerSTTService(SegmentedSTTService):
    """SegmentedSTTService: nhận từng đoạn nói (sau VAD), trả về một TranscriptionFrame."""

    Settings = STTSettings
    _settings: Settings

    @property
    def wants_wav_segments(self) -> bool:
        return False

    @property
    def segment_sample_rate(self) -> int:
        return SAMPLE_RATE

    def __init__(
        self,
        *,
        repo: str = DEFAULT_REPO,
        model_dir: str = "",
        quantize: str = "int8",
        num_threads: int = 4,
        language: Language | None = Language.VI,
        **kwargs: object,
    ) -> None:
        super().__init__(settings=STTSettings(language=language), **kwargs)
        self._recognizer = load_recognizer(repo, model_dir, quantize, num_threads)

    def can_generate_metrics(self) -> bool:
        return True

    def _decode(self, audio: bytes) -> str:
        samples = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
        stream = self._recognizer.create_stream()
        stream.accept_waveform(SAMPLE_RATE, samples)
        self._recognizer.decode_streams([stream])
        return stream.result.text.strip()

    async def run_stt(self, audio: bytes) -> AsyncGenerator[Frame | None, None]:
        await self.start_processing_metrics()
        try:
            text = await asyncio.to_thread(self._decode, audio)
        except Exception as e:  # noqa: BLE001
            yield ErrorFrame(f"Gipformer lỗi: {e}")
            return
        finally:
            await self.stop_processing_metrics()
        if text:
            logger.debug(f"Transcription: [{text}]")
            yield TranscriptionFrame(text, self._user_id, time_now_iso8601(), Language.VI)
