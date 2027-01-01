"""Local speech-to-text transcription via Faster-Whisper without medical decisions."""

from __future__ import annotations

import asyncio
import io
import logging
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal, Protocol

from anyio import to_process
from fastapi import UploadFile

from .config import MAX_AUDIO_SECONDS, Settings
from .models import Language, TranscriptionResult

logger = logging.getLogger(__name__)

TranscribeCode = Literal[
    'unsupported_audio_format',
    'audio_too_large',
    'audio_too_long',
    'transcript_too_long',
    'empty_audio',
    'invalid_audio',
    'transcriber_timeout',
    'transcriber_unavailable',
]

ALLOWED_CONTENT_TYPES = frozenset({
    'audio/webm', 'audio/ogg', 'application/ogg', 'audio/opus',
    'audio/wav', 'audio/x-wav', 'audio/wave', 'audio/vnd.wave',
    'audio/mpeg', 'audio/mp3', 'audio/mp4', 'audio/x-m4a', 'audio/aac',
    'audio/flac', 'audio/x-flac',
})

ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {'.webm', '.ogg', '.opus', '.wav', '.mp3', '.m4a', '.mp4', '.aac', '.flac'}
)

WHISPER_LANGUAGES: dict[Language, str] = {
    'fr': 'fr',
    'ar': 'ar',
    'ary': 'ar',
}

SAMPLE_RATE = 16000


class TranscribeError(Exception):
    def __init__(self, code: TranscribeCode) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class TranscriptOutput:
    text: str
    audio_duration_ms: float | None = None


class Transcriber(Protocol):
    async def transcribe(self, audio: bytes, language: Language) -> TranscriptOutput: ...


def _decode_audio(audio: bytes):
    """Bound decoded PCM, including streams with no duration header (MediaRecorder)."""
    import av
    import numpy as np

    resampler = av.audio.resampler.AudioResampler(format='s16', layout='mono', rate=SAMPLE_RATE)
    pcm = io.BytesIO()

    def append(frame):
        for chunk in resampler.resample(frame):
            if pcm.tell() + chunk.samples * 2 > MAX_AUDIO_SECONDS * SAMPLE_RATE * 2:
                raise TranscribeError('audio_too_long')
            pcm.write(chunk.to_ndarray())

    # Keep demuxing local to the submitted buffer. Never follow playlist URLs.
    options = {'format_whitelist': 'matroska,webm,ogg,wav,mp3,mov,mp4,m4a,3gp,3g2,mj2,aac,flac'}
    try:
        with av.open(io.BytesIO(audio), mode='r', options=options) as container:
            if not container.streams.audio:
                raise TranscribeError('invalid_audio')
            for frame in container.decode(audio=0):
                append(frame)
            append(None)
    except (av.error.FFmpegError, ValueError, EOFError) as exc:
        raise TranscribeError('invalid_audio') from exc

    if not pcm.tell():
        raise TranscribeError('empty_audio')
    return np.frombuffer(pcm.getbuffer(), dtype=np.int16).astype(np.float32) / 32768.0


class FixtureTranscriber:
    """Validate audio but return deterministic texts for offline tests only."""

    DEFAULT_TEXTS: dict[Language, str] = {
        'fr': 'Un adulte saigne abondamment du bras',
        'ar': 'شخص بالغ ينزف بشدة من الذراع',
        'ary': 'واحد السيد كينزف بزاف من يدو',
    }

    def __init__(self, texts: dict[Language, str] | None = None) -> None:
        self.texts = self.DEFAULT_TEXTS if texts is None else texts

    async def transcribe(self, audio: bytes, language: Language) -> TranscriptOutput:
        samples = await asyncio.to_thread(_decode_audio, audio)
        return TranscriptOutput(self.texts.get(language, ''), len(samples) * 1000 / SAMPLE_RATE)


@dataclass(frozen=True)
class ModelConfig:
    size: str
    device: str
    compute_type: str
    directory: str | None


@lru_cache(maxsize=1)
def _get_model(config: ModelConfig):
    # Reuse the loaded model across requests in this worker.
    from faster_whisper import WhisperModel

    if config.directory:
        Path(config.directory).mkdir(parents=True, exist_ok=True)
    return WhisperModel(
        config.size,
        device=config.device,
        compute_type=config.compute_type,
        download_root=config.directory,
    )


def _warm_up(config: ModelConfig) -> None:
    _get_model(config)


def _run_sync(config: ModelConfig, audio: bytes, language: Language) -> TranscriptOutput:
    samples = _decode_audio(audio)
    model = _get_model(config)
    segments, _ = model.transcribe(
        samples,
        language=WHISPER_LANGUAGES[language],
        task='transcribe',
        vad_filter=True,
        condition_on_previous_text=False,
    )
    text = ' '.join(part for segment in segments if (part := segment.text.strip()))
    return TranscriptOutput(text, len(samples) * 1000 / SAMPLE_RATE)


class FasterWhisperTranscriber:
    """Serialize local inference and terminate the worker on timeout or cancellation."""

    def __init__(self, settings: Settings) -> None:
        self.config = ModelConfig(
            settings.whisper_model,
            settings.whisper_device,
            settings.whisper_compute_type,
            settings.whisper_model_dir or None,
        )
        self.timeout_seconds = settings.whisper_timeout_seconds
        self._lock = asyncio.Lock()

    async def warm_up(self) -> None:
        async with self._lock:
            await to_process.run_sync(_warm_up, self.config, cancellable=True)

    async def transcribe(self, audio: bytes, language: Language) -> TranscriptOutput:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                async with self._lock:
                    return await to_process.run_sync(
                        _run_sync, self.config, audio, language, cancellable=True
                    )
        except TimeoutError as exc:
            logger.warning('Whisper transcription timed out')
            raise TranscribeError('transcriber_timeout') from exc
        except TranscribeError:
            raise
        except Exception as exc:
            logger.error('Whisper transcriber failure (%s)', type(exc).__name__)
            raise TranscribeError('transcriber_unavailable') from exc


def validate_audio_type(filename: str | None, content_type: str | None) -> None:
    """Check declared formats before decoding the actual audio stream."""
    mime = (content_type or '').split(';', 1)[0].strip().lower()
    ext = Path(filename).suffix.lower() if filename else ''
    if mime and mime != 'application/octet-stream' and mime not in ALLOWED_CONTENT_TYPES:
        raise TranscribeError('unsupported_audio_format')
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise TranscribeError('unsupported_audio_format')
    if not ext and mime not in ALLOWED_CONTENT_TYPES:
        raise TranscribeError('unsupported_audio_format')


async def transcribe_upload(
    transcriber: Transcriber,
    upload: UploadFile,
    language: Language,
    *,
    max_audio_bytes: int,
) -> TranscriptionResult:
    """Bound the upload in memory and close FastAPI's spool before inference."""
    try:
        validate_audio_type(upload.filename, upload.content_type)
        if upload.size is not None and upload.size > max_audio_bytes:
            raise TranscribeError('audio_too_large')
        audio = await upload.read(max_audio_bytes + 1)
        if len(audio) > max_audio_bytes:
            raise TranscribeError('audio_too_large')
        if not audio:
            raise TranscribeError('empty_audio')
    finally:
        await upload.close()

    started = time.perf_counter()
    output = await transcriber.transcribe(audio, language)
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    text = output.text.strip()
    if not text:
        raise TranscribeError('empty_audio')
    if len(text) > 500:
        raise TranscribeError('transcript_too_long')
    return TranscriptionResult(
        text=text,
        language=language,
        latency_ms=latency_ms,
        audio_duration_ms=output.audio_duration_ms,
    )
