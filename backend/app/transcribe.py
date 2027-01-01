"""Local speech-to-text transcription via Faster-Whisper without medical decisions."""

from __future__ import annotations

import asyncio
import gc
import io
import logging
import math
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from fastapi import UploadFile

from .config import Settings
from .models import Language, TranscriptionResult

logger = logging.getLogger(__name__)

TranscribeCode = Literal[
    'unsupported_audio_format',
    'audio_too_large',
    'empty_audio',
    'invalid_audio',
    'transcriber_timeout',
    'transcriber_unavailable',
]

ALLOWED_CONTENT_TYPES: dict[str, str] = {
    'audio/webm': '.webm',
    'audio/ogg': '.ogg',
    'application/ogg': '.ogg',
    'audio/opus': '.opus',
    'audio/wav': '.wav',
    'audio/x-wav': '.wav',
    'audio/wave': '.wav',
    'audio/vnd.wave': '.wav',
    'audio/mpeg': '.mp3',
    'audio/mp3': '.mp3',
    'audio/mp4': '.m4a',
    'audio/x-m4a': '.m4a',
    'audio/aac': '.aac',
    'audio/flac': '.flac',
    'audio/x-flac': '.flac',
}

ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {'.webm', '.ogg', '.opus', '.wav', '.mp3', '.m4a', '.mp4', '.aac', '.flac'}
)

WHISPER_LANGUAGES: dict[Language, str] = {
    'fr': 'fr',
    'ar': 'ar',
    'ary': 'ar',
}

CHUNK_SIZE = 64 * 1024


class TranscribeError(Exception):
    def __init__(self, code: TranscribeCode) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class TranscriptOutput:
    text: str
    audio_duration_ms: float | None = None


class Transcriber(Protocol):
    async def transcribe(self, audio_path: Path, language: Language) -> TranscriptOutput: ...
    async def check(self) -> bool: ...


class FixtureTranscriber:
    """Deterministic local transcriber for offline simulation and unit tests."""

    DEFAULT_TEXTS: dict[Language, str] = {
        'fr': 'Un adulte saigne abondamment du bras',
        'ar': 'شخص بالغ ينزف بشدة من الذراع',
        'ary': 'واحد السيد كينزف بزاف من يدو',
    }

    def __init__(
        self,
        texts: dict[Language, str] | None = None,
        audio_duration_ms: float | None = 1200.0,
    ) -> None:
        self.texts = dict(self.DEFAULT_TEXTS if texts is None else texts)
        self.audio_duration_ms = audio_duration_ms

    async def transcribe(self, audio_path: Path, language: Language) -> TranscriptOutput:
        if not audio_path.is_file() or audio_path.stat().st_size <= 0:
            raise TranscribeError('empty_audio')
        return TranscriptOutput(
            text=self.texts.get(language, ''),
            audio_duration_ms=self.audio_duration_ms,
        )

    async def check(self) -> bool:
        return True


class FasterWhisperTranscriber:
    """CPU/GPU local Faster-Whisper adapter with bounded concurrency and timeouts."""

    def __init__(self, settings: Settings) -> None:
        self.model_size = settings.whisper_model
        self.device = settings.whisper_device
        self.compute_type = settings.whisper_compute_type
        self.model_dir = settings.whisper_model_dir or None
        self.timeout_seconds = settings.whisper_timeout_seconds
        self._model = None
        self._model_lock = threading.Lock()
        self._semaphore = asyncio.Semaphore(1)

    def _get_model(self):
        if self._model is not None:
            return self._model
        with self._model_lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                if self.model_dir:
                    Path(self.model_dir).mkdir(parents=True, exist_ok=True)
                self._model = WhisperModel(
                    self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                    download_root=self.model_dir,
                )
            return self._model

    def _decode_audio(self, audio_path: Path):
        import av
        import numpy as np

        resampler = av.audio.resampler.AudioResampler(
            format='s16',
            layout='mono',
            rate=16000,
        )
        raw_buffer = io.BytesIO()
        try:
            with av.open(str(audio_path), mode='r') as container:
                if not container.streams.audio:
                    raise TranscribeError('invalid_audio')
                for frame in container.decode(audio=0):
                    for resampled in resampler.resample(frame):
                        raw_buffer.write(resampled.to_ndarray())
                for resampled in resampler.resample(None):
                    raw_buffer.write(resampled.to_ndarray())
        finally:
            del resampler
            gc.collect()

        data = raw_buffer.getbuffer()
        if len(data) == 0:
            raise TranscribeError('empty_audio')
        return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0

    def _run_sync(self, audio_path: Path, language: Language) -> TranscriptOutput:
        audio = self._decode_audio(audio_path)
        model = self._get_model()
        whisper_lang = WHISPER_LANGUAGES[language]
        segments, info = model.transcribe(
            audio,
            language=whisper_lang,
            task='transcribe',
            vad_filter=True,
            condition_on_previous_text=False,
        )
        parts = [segment.text.strip() for segment in segments if segment.text and segment.text.strip()]
        text = ' '.join(parts).strip()
        duration = getattr(info, 'duration', None)
        duration_ms = (
            round(float(duration) * 1000.0, 2)
            if isinstance(duration, (int, float)) and math.isfinite(duration) and duration >= 0
            else None
        )
        return TranscriptOutput(text=text, audio_duration_ms=duration_ms)

    async def transcribe(self, audio_path: Path, language: Language) -> TranscriptOutput:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                async with self._semaphore:
                    return await asyncio.to_thread(self._run_sync, audio_path, language)
        except TimeoutError as exc:
            logger.warning('Whisper transcription timed out')
            raise TranscribeError('transcriber_timeout') from exc
        except TranscribeError:
            raise
        except Exception as exc:  # noqa: BLE001 - map codec/runtime failures without leaking text
            if type(exc).__module__.startswith('av') or isinstance(exc, (ValueError, EOFError)):
                logger.warning('Audio decode error (%s)', type(exc).__name__)
                raise TranscribeError('invalid_audio') from exc
            logger.error('Whisper transcriber failure (%s)', type(exc).__name__)
            raise TranscribeError('transcriber_unavailable') from exc

    async def check(self) -> bool:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                await asyncio.to_thread(self._get_model)
                return True
        except Exception:  # noqa: BLE001
            return False


def resolve_audio_suffix(filename: str | None, content_type: str | None) -> str:
    """Validate audio MIME type and extension, returning a safe temp file suffix."""
    mime = (content_type or '').split(';', 1)[0].strip().lower()
    ext = Path(filename).suffix.lower() if filename else ''
    if mime and mime != 'application/octet-stream' and mime not in ALLOWED_CONTENT_TYPES:
        raise TranscribeError('unsupported_audio_format')
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise TranscribeError('unsupported_audio_format')
    suffix = ALLOWED_CONTENT_TYPES.get(mime) or ext
    if not suffix:
        raise TranscribeError('unsupported_audio_format')
    return suffix


async def _write_upload_temp(
    upload: UploadFile,
    suffix: str,
    max_audio_bytes: int,
) -> Path:
    total_bytes = 0
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='wb',
            prefix='secoursia-audio-',
            suffix=suffix,
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_audio_bytes:
                    raise TranscribeError('audio_too_large')
                handle.write(chunk)
        if total_bytes == 0:
            raise TranscribeError('empty_audio')
        return temp_path
    except Exception:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise


async def transcribe_upload(
    transcriber: Transcriber,
    upload: UploadFile,
    language: Language,
    *,
    max_audio_bytes: int,
) -> TranscriptionResult:
    """Validate, stream to temp file, transcribe, measure latency, and delete temp audio."""
    temp_path: Path | None = None
    try:
        suffix = resolve_audio_suffix(upload.filename, upload.content_type)
        temp_path = await _write_upload_temp(upload, suffix, max_audio_bytes)
        started = time.perf_counter()
        output = await transcriber.transcribe(temp_path, language)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        text = output.text.strip()
        if not text:
            raise TranscribeError('empty_audio')
        return TranscriptionResult(
            text=text,
            language=language,
            latency_ms=latency_ms,
            audio_duration_ms=output.audio_duration_ms,
        )
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        await upload.close()
