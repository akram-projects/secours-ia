"""Regression and contract checks for local speech-to-text transcription."""

import asyncio
import io
import logging
import os
import tempfile
import threading
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest
import app.transcribe as transcription
from anyio import to_process
from app.config import Settings
from app.main import create_app
from app.transcribe import (
    FasterWhisperTranscriber,
    FixtureTranscriber,
    TranscribeError,
    TranscriptOutput,
)
from fastapi import UploadFile
from fastapi.testclient import TestClient


def make_wav_bytes(duration_frames: int = 1600, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b'\x00\x00' * duration_frames)
    return buf.getvalue()


@pytest.fixture
def isolated_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv('TMPDIR', str(tmp_path))
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))
    return tmp_path


@pytest.mark.parametrize(
    'language,expected_text',
    [
        ('fr', 'Un adulte saigne abondamment du bras'),
        ('ar', 'شخص بالغ ينزف بشدة من الذراع'),
        ('ary', 'واحد راشد كينزف بزاف من يدو'),
    ],
)
def test_transcribe_languages_and_workflow_separation(
    isolated_tmp: Path, language: str, expected_text: str
):
    wav = make_wav_bytes()
    with TestClient(create_app(Settings())) as client:
        assert client.get('/api/health').json()['transcription'] is False
        session = client.post('/api/sessions', json={'language': language}).json()
        session_path = f"/api/sessions/{session['session_id']}"

        response = client.post(
            '/api/transcriptions',
            files={'audio': ('clip.wav', wav, 'audio/wav')},
            data={'language': language},
        )
        assert response.status_code == 200, response.text
        assert response.headers['cache-control'] == 'no-store'
        assert response.headers['x-content-type-options'] == 'nosniff'
        payload = response.json()
        assert payload['text'] == expected_text
        assert payload['language'] == language
        assert payload['clinical_ready'] is False
        assert isinstance(payload['latency_ms'], float) and payload['latency_ms'] >= 0.0
        assert set(payload) == {
            'text',
            'language',
            'latency_ms',
            'audio_duration_ms',
            'clinical_ready',
        }
        assert list(isolated_tmp.iterdir()) == []

        # Transcription alone must leave the session completely unchanged.
        unchanged = client.get(session_path).json()
        assert unchanged['revision'] == 0
        assert unchanged['node'] == 'intake'
        assert unchanged['incident'] is None
        assert unchanged['record'] is None

        # Existing workflow still performs classification separately on explicit submission.
        turn = client.post(
            f'{session_path}/turn',
            json={'revision': 0, 'action': 'message', 'text': payload['text']},
        )
        assert turn.status_code == 200
        body = turn.json()
        assert body['incident'] == 'bleeding'
        assert body['node'] == 'scene'
        assert body['revision'] == 1
        assert body['record']['language'] == language


@pytest.mark.parametrize(
    'filename,content_type',
    [
        ('blob', 'audio/webm;codecs=opus'),
        ('voice.ogg', 'audio/ogg;codecs=opus'),
        ('voice.m4a', 'audio/mp4'),
        ('voice.mp3', 'audio/mpeg'),
        ('voice.wav', 'application/octet-stream'),
    ],
)
def test_supported_audio_formats_accepted(isolated_tmp: Path, filename: str, content_type: str):
    with TestClient(create_app(Settings())) as client:
        response = client.post(
            '/api/transcriptions',
            files={'audio': (filename, make_wav_bytes(), content_type)},
            data={'language': 'fr'},
        )
    assert response.status_code == 200
    assert list(isolated_tmp.iterdir()) == []


@pytest.mark.parametrize(
    'filename,content_type',
    [
        ('notes.txt', 'text/plain'),
        ('fake.wav', 'text/plain'),
        ('script.py', 'audio/wav'),
        ('document.pdf', 'application/pdf'),
        ('blob', 'application/octet-stream'),
    ],
)
def test_unsupported_audio_formats_rejected(isolated_tmp: Path, filename: str, content_type: str):
    with TestClient(create_app(Settings())) as client:
        response = client.post(
            '/api/transcriptions',
            files={'audio': (filename, make_wav_bytes(), content_type)},
            data={'language': 'fr'},
        )
    assert response.status_code == 415
    assert response.json()['code'] == 'unsupported_audio_format'
    assert list(isolated_tmp.iterdir()) == []


def test_empty_upload_and_silent_audio_rejected(isolated_tmp: Path):
    with TestClient(create_app(Settings())) as client:
        empty = client.post(
            '/api/transcriptions',
            files={'audio': ('empty.wav', b'', 'audio/wav')},
            data={'language': 'fr'},
        )
    assert empty.status_code == 422
    assert empty.json()['code'] == 'empty_audio'
    assert list(isolated_tmp.iterdir()) == []

    silent_transcriber = FixtureTranscriber(texts={'fr': '   '})
    with TestClient(create_app(Settings(), transcriber=silent_transcriber)) as client:
        silent = client.post(
            '/api/transcriptions',
            files={'audio': ('silence.wav', make_wav_bytes(), 'audio/wav')},
            data={'language': 'fr'},
        )
    assert silent.status_code == 422
    assert silent.json()['code'] == 'empty_audio'
    assert list(isolated_tmp.iterdir()) == []


def test_oversized_audio_rejected_and_cleaned_up(isolated_tmp: Path):
    settings = Settings(whisper_max_audio_bytes=128)
    with TestClient(create_app(settings)) as client:
        response = client.post(
            '/api/transcriptions',
            files={'audio': ('big.wav', b'R' * 256, 'audio/wav')},
            data={'language': 'fr'},
        )
    assert response.status_code == 413
    assert response.json()['code'] == 'audio_too_large'
    assert list(isolated_tmp.iterdir()) == []


def test_multipart_limit_includes_unexpected_files(isolated_tmp):
    with TestClient(create_app(Settings(whisper_max_audio_bytes=4096))) as client:
        response = client.post(
            '/api/transcriptions',
            files={
                'audio': ('clip.wav', make_wav_bytes(), 'audio/wav'),
                'extra': ('extra.wav', bytes(100000), 'audio/wav'),
            },
        )
    assert response.status_code == 413
    assert response.json()['code'] == 'audio_too_large'
    assert list(isolated_tmp.iterdir()) == []


def test_invalid_language_is_redacted():
    with TestClient(create_app(Settings())) as client:
        response = client.post(
            '/api/transcriptions',
            files={'audio': ('clip.wav', make_wav_bytes(), 'audio/wav')},
            data={'language': 'secret-lang'},
        )
    assert response.status_code == 422
    assert response.json()['code'] == 'invalid_request'
    assert 'secret-lang' not in response.text


def test_method_not_allowed_on_transcribe():
    with TestClient(create_app(Settings())) as client:
        response = client.get('/api/transcriptions')
    assert response.status_code == 405
    assert response.headers['allow'] == 'POST'
    assert response.headers['cache-control'] == 'no-store'


def test_transcriber_decode_timeout_and_runtime_errors_cleanup_and_redact(
    isolated_tmp: Path, caplog: pytest.LogCaptureFixture
):
    class BrokenTranscriber:
        def __init__(self, code: str) -> None:
            self.code = code

        async def transcribe(self, audio: bytes, language: str) -> TranscriptOutput:
            assert audio == make_wav_bytes()
            if self.code == 'crash':
                raise RuntimeError('secret-audio-leak')
            raise TranscribeError(self.code)  # type: ignore[arg-type]

    for code, expected_status in [
        ('invalid_audio', 422),
        ('transcriber_timeout', 504),
        ('transcriber_unavailable', 503),
    ]:
        with TestClient(create_app(Settings(), transcriber=BrokenTranscriber(code))) as client:
            response = client.post(
                '/api/transcriptions',
                files={'audio': ('secret-name.wav', make_wav_bytes(), 'audio/wav')},
                data={'language': 'fr'},
            )
        assert response.status_code == expected_status
        assert response.json()['code'] == code
        assert 'secret-name' not in response.text
        assert list(isolated_tmp.iterdir()) == []

    with (
        caplog.at_level(logging.ERROR),
        TestClient(create_app(Settings(), transcriber=BrokenTranscriber('crash'))) as client,
    ):
        crash = client.post(
            '/api/transcriptions',
            files={'audio': ('secret-name.wav', make_wav_bytes(), 'audio/wav')},
            data={'language': 'fr'},
        )
    assert crash.status_code == 500
    assert crash.json()['code'] == 'internal_error'
    assert 'secret-audio-leak' not in caplog.text
    assert 'secret-name' not in caplog.text
    assert list(isolated_tmp.iterdir()) == []


def test_faster_whisper_adapter_language_mapping_and_error_mapping(monkeypatch):
    import numpy as np

    calls: list[tuple[int, str, bool, bool]] = []

    class FakeModel:
        def transcribe(
            self,
            audio,
            *,
            language: str,
            task: str,
            vad_filter: bool,
            condition_on_previous_text: bool,
        ):
            assert isinstance(audio, np.ndarray) and audio.dtype == np.float32
            calls.append((len(audio), language, vad_filter, condition_on_previous_text))
            assert task == 'transcribe'
            return (
                [SimpleNamespace(text='  Bonjour '), SimpleNamespace(text=' secours ')],
                SimpleNamespace(duration=1.25),
            )

    adapter = FasterWhisperTranscriber(Settings(transcriber='faster_whisper'))
    monkeypatch.setattr(transcription, '_get_model', lambda config: FakeModel())
    audio = make_wav_bytes()
    res_ary = transcription._run_sync(adapter.config, audio, 'ary')
    assert res_ary == TranscriptOutput(text='Bonjour secours', audio_duration_ms=100.0)
    assert calls[-1] == (1600, 'ar', True, False)
    assert transcription._run_sync(adapter.config, audio, 'fr').text == 'Bonjour secours'
    assert calls[-1][1] == 'fr'

    with pytest.raises(TranscribeError) as exc_info:
        transcription._run_sync(adapter.config, b'not-a-valid-wav-container', 'fr')
    assert exc_info.value.code == 'invalid_audio'
    with pytest.raises(TranscribeError) as too_long:
        transcription._run_sync(adapter.config, make_wav_bytes(320001), 'fr')
    assert too_long.value.code == 'audio_too_long'
    assert len(calls) == 2


def _slow_inference(config, audio, language):
    time.sleep(10)


@pytest.mark.asyncio
async def test_timeout_kills_worker_before_next_inference(monkeypatch):
    # Reuse a started process so startup time cannot cause a spurious timeout.
    pid = await to_process.run_sync(os.getpid)
    monkeypatch.setattr(transcription, '_run_sync', _slow_inference)
    adapter = FasterWhisperTranscriber(Settings(whisper_timeout_seconds=0.25))
    with pytest.raises(TranscribeError) as timeout:
        await adapter.transcribe(make_wav_bytes(), 'fr')
    assert timeout.value.code == 'transcriber_timeout'
    assert await to_process.run_sync(os.getpid) != pid


@pytest.mark.asyncio
async def test_cancel_during_read_closes_upload(isolated_tmp):
    class CancelledUpload(UploadFile):
        async def read(self, size=-1):
            self.file.read(10)
            raise asyncio.CancelledError()

    upload = CancelledUpload(io.BytesIO(make_wav_bytes()), filename='clip.wav')
    with pytest.raises(asyncio.CancelledError):
        await transcription.transcribe_upload(
            FixtureTranscriber(), upload, 'fr', max_audio_bytes=5242880
        )
    assert upload.file.closed
    assert list(isolated_tmp.iterdir()) == []


def test_client_contract_and_legacy_route():
    with TestClient(create_app(Settings())) as client:
        assert client.get('/api/health').json()['transcription'] is False
        old = client.post('/api/transcribe', files={'file': ('clip.wav', make_wav_bytes())})
        assert old.status_code == 200
        response = client.post(
            '/api/transcriptions',
            files={'audio': ('voice.wav', make_wav_bytes(), 'audio/wav')},
            data={'language': 'fr'},
        )
        assert response.status_code == 200
        assert response.json()['text'] == FixtureTranscriber.DEFAULT_TEXTS['fr']


def test_initial_download_outlives_request_but_stops_on_shutdown(monkeypatch):
    started = threading.Event()
    stopped = threading.Event()

    async def downloading(fn, config, *, cancellable):
        assert fn is transcription._warm_up and cancellable
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr(to_process, 'run_sync', downloading)
    settings = Settings(transcriber='faster_whisper', whisper_timeout_seconds=0.05)
    with TestClient(create_app(settings)) as client:
        assert started.wait(2)
        assert client.get('/api/health').json()['transcription'] is True
        assert client.post('/api/sessions').status_code == 201
        response = client.post(
            '/api/transcriptions', files={'audio': ('voice.wav', make_wav_bytes(), 'audio/wav')}
        )
        assert response.status_code == 504
        assert not stopped.is_set()
    assert stopped.is_set()


def test_duration_limit_and_corrupt_audio(isolated_tmp):
    with TestClient(create_app(Settings())) as client:
        for data, status, code in [
            (make_wav_bytes(320000), 200, None),
            (make_wav_bytes(320001), 413, 'audio_too_long'),
            (make_wav_bytes(21 * 8000, 8000), 413, 'audio_too_long'),
            (b'corrupt', 422, 'invalid_audio'),
        ]:
            response = client.post(
                '/api/transcriptions', files={'audio': ('voice.wav', data, 'audio/wav')}
            )
            assert response.status_code == status
            assert response.json().get('code') == code
        assert list(isolated_tmp.iterdir()) == []


def test_upload_and_transcript_limits():
    fixture = FixtureTranscriber(texts={'fr': 'a' * 501, 'ar': 'b' * 500})
    with TestClient(create_app(Settings(), transcriber=fixture)) as client:
        for language, data, status, code in [
            ('fr', bytes(5 * 1024 * 1024 + 1), 413, 'audio_too_large'),
            ('fr', make_wav_bytes(), 422, 'transcript_too_long'),
            ('ar', make_wav_bytes(), 200, None),
        ]:
            response = client.post(
                '/api/transcriptions',
                files={'audio': ('voice.wav', data, 'audio/wav')},
                data={'language': language},
            )
            assert response.status_code == status
            assert response.json().get('code') == code


@pytest.mark.parametrize(
    'bad_settings',
    [
        Settings(transcriber='other'),
        Settings(whisper_device='tpu'),
        Settings(whisper_model='   '),
        Settings(whisper_compute_type=''),
        Settings(whisper_max_audio_bytes=0),
        Settings(whisper_timeout_seconds=0),
        Settings(whisper_timeout_seconds=float('nan')),
        Settings(whisper_max_audio_bytes=5242881),
    ],
)
def test_invalid_transcriber_settings(bad_settings: Settings):
    with pytest.raises(ValueError):
        bad_settings.validate()


def test_openapi_exposes_transcribe_endpoint():
    schema = create_app(Settings()).openapi()
    assert '/api/transcriptions' in schema['paths']
    assert 'post' in schema['paths']['/api/transcriptions']
    assert 'TranscriptionResult' in schema['components']['schemas']
