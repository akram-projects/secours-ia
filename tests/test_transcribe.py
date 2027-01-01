"""Regression and contract checks for local speech-to-text transcription."""

import asyncio
import io
import logging
import tempfile
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.config import Settings
from app.main import create_app
from app.transcribe import (
    FasterWhisperTranscriber,
    FixtureTranscriber,
    TranscribeError,
    TranscriptOutput,
)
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
        ('ary', 'واحد السيد كينزف بزاف من يدو'),
    ],
)
def test_transcribe_languages_and_workflow_separation(
    isolated_tmp: Path, language: str, expected_text: str
):
    wav = make_wav_bytes()
    with TestClient(create_app(Settings())) as client:
        response = client.post(
            '/api/transcribe',
            files={'file': ('clip.wav', wav, 'audio/wav')},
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

        # Existing workflow still performs classification separately.
        session = client.post('/api/sessions', json={'language': language}).json()
        if language == 'fr':
            turn = client.post(
                f"/api/sessions/{session['session_id']}/turn",
                json={'revision': 0, 'action': 'message', 'text': payload['text']},
            )
            assert turn.status_code == 200
            assert turn.json()['incident'] == 'bleeding'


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
            '/api/transcribe',
            files={'file': (filename, make_wav_bytes(), content_type)},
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
            '/api/transcribe',
            files={'file': (filename, make_wav_bytes(), content_type)},
            data={'language': 'fr'},
        )
    assert response.status_code == 415
    assert response.json()['code'] == 'unsupported_audio_format'
    assert list(isolated_tmp.iterdir()) == []


def test_empty_upload_and_silent_audio_rejected(isolated_tmp: Path):
    with TestClient(create_app(Settings())) as client:
        empty = client.post(
            '/api/transcribe',
            files={'file': ('empty.wav', b'', 'audio/wav')},
            data={'language': 'fr'},
        )
    assert empty.status_code == 422
    assert empty.json()['code'] == 'empty_audio'
    assert list(isolated_tmp.iterdir()) == []

    silent_transcriber = FixtureTranscriber(texts={'fr': '   '})
    with TestClient(create_app(Settings(), transcriber=silent_transcriber)) as client:
        silent = client.post(
            '/api/transcribe',
            files={'file': ('silence.wav', make_wav_bytes(), 'audio/wav')},
            data={'language': 'fr'},
        )
    assert silent.status_code == 422
    assert silent.json()['code'] == 'empty_audio'
    assert list(isolated_tmp.iterdir()) == []


def test_oversized_audio_rejected_and_cleaned_up(isolated_tmp: Path):
    settings = Settings(whisper_max_audio_bytes=128)
    with TestClient(create_app(settings)) as client:
        response = client.post(
            '/api/transcribe',
            files={'file': ('big.wav', b'R' * 256, 'audio/wav')},
            data={'language': 'fr'},
        )
    assert response.status_code == 413
    assert response.json()['code'] == 'audio_too_large'
    assert list(isolated_tmp.iterdir()) == []


def test_invalid_language_is_redacted():
    with TestClient(create_app(Settings())) as client:
        response = client.post(
            '/api/transcribe',
            files={'file': ('clip.wav', make_wav_bytes(), 'audio/wav')},
            data={'language': 'secret-lang'},
        )
    assert response.status_code == 422
    assert response.json()['code'] == 'invalid_request'
    assert 'secret-lang' not in response.text


def test_method_not_allowed_on_transcribe():
    with TestClient(create_app(Settings())) as client:
        response = client.get('/api/transcribe')
    assert response.status_code == 405
    assert response.headers['allow'] == 'POST'
    assert response.headers['cache-control'] == 'no-store'


def test_transcriber_decode_timeout_and_runtime_errors_cleanup_and_redact(
    isolated_tmp: Path, caplog: pytest.LogCaptureFixture
):
    class BrokenTranscriber:
        def __init__(self, code: str) -> None:
            self.code = code

        async def transcribe(self, audio_path: Path, language: str) -> TranscriptOutput:
            assert audio_path.is_file()
            if self.code == 'crash':
                raise RuntimeError('secret-audio-leak')
            raise TranscribeError(self.code)  # type: ignore[arg-type]

        async def check(self) -> bool:
            return False

    for code, expected_status in [
        ('invalid_audio', 422),
        ('transcriber_timeout', 504),
        ('transcriber_unavailable', 503),
    ]:
        with TestClient(create_app(Settings(), transcriber=BrokenTranscriber(code))) as client:
            response = client.post(
                '/api/transcribe',
                files={'file': ('secret-name.wav', make_wav_bytes(), 'audio/wav')},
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
            '/api/transcribe',
            files={'file': ('secret-name.wav', make_wav_bytes(), 'audio/wav')},
            data={'language': 'fr'},
        )
    assert crash.status_code == 500
    assert crash.json()['code'] == 'internal_error'
    assert 'secret-audio-leak' not in caplog.text
    assert 'secret-name' not in caplog.text
    assert list(isolated_tmp.iterdir()) == []


@pytest.mark.asyncio
async def test_faster_whisper_adapter_language_mapping_and_error_mapping(tmp_path: Path):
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
    adapter._model = FakeModel()
    audio = tmp_path / 'sample.wav'
    audio.write_bytes(make_wav_bytes())

    res_ary = await adapter.transcribe(audio, 'ary')
    assert res_ary == TranscriptOutput(text='Bonjour secours', audio_duration_ms=1250.0)
    assert calls[-1] == (1600, 'ar', True, False)

    res_fr = await adapter.transcribe(audio, 'fr')
    assert res_fr.text == 'Bonjour secours'
    assert calls[-1][1] == 'fr'

    bad_audio = tmp_path / 'corrupt.wav'
    bad_audio.write_bytes(b'not-a-valid-wav-container')
    with pytest.raises(TranscribeError) as exc_info:
        await adapter.transcribe(bad_audio, 'fr')
    assert exc_info.value.code == 'invalid_audio'

    class SlowModel:
        def transcribe(self, *args, **kwargs):
            import time

            time.sleep(0.2)
            return ([], SimpleNamespace(duration=0.1))

    slow_adapter = FasterWhisperTranscriber(
        Settings(transcriber='faster_whisper', whisper_timeout_seconds=0.05)
    )
    slow_adapter._model = SlowModel()
    with pytest.raises(TranscribeError) as timeout_info:
        await slow_adapter.transcribe(audio, 'fr')
    assert timeout_info.value.code == 'transcriber_timeout'


@pytest.mark.parametrize(
    'bad_settings',
    [
        Settings(transcriber='other'),
        Settings(whisper_device='tpu'),
        Settings(whisper_model='   '),
        Settings(whisper_compute_type=''),
        Settings(whisper_max_audio_bytes=0),
        Settings(whisper_timeout_seconds=0),
    ],
)
def test_invalid_transcriber_settings(bad_settings: Settings):
    with pytest.raises(ValueError):
        bad_settings.validate()


def test_openapi_exposes_transcribe_endpoint():
    schema = create_app(Settings()).openapi()
    assert '/api/transcribe' in schema['paths']
    assert 'post' in schema['paths']['/api/transcribe']
    assert 'TranscriptionResult' in schema['components']['schemas']
