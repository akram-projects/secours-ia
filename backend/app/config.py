"""Application settings. Only explicit environment variables are consulted."""

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_AUDIO_SECONDS = 20


@dataclass(frozen=True)
class Settings:
    mode: str = 'demo'
    classifier: str = 'fixture'
    graph: str = 'python'
    repository: str = 'json'
    qdrant_url: str = 'http://localhost:6333'
    qdrant_key: str = field(default='', repr=False)
    groq_key: str = field(default='', repr=False)
    groq_model: str = 'openai/gpt-oss-20b'
    allow_cloud: bool = False
    session_db_path: str = ':memory:'
    rate_limit_per_minute: int = 0
    session_create_limit_per_minute: int = 0
    trust_proxy_headers: bool = False
    transcriber: str = 'fixture'
    whisper_model: str = 'small'
    whisper_device: str = 'cpu'
    whisper_compute_type: str = 'int8'
    whisper_model_dir: str = ''
    whisper_max_audio_bytes: int = MAX_AUDIO_BYTES
    whisper_timeout_seconds: float = 18.0

    @classmethod
    def env(cls) -> 'Settings':
        return cls(
            mode=os.getenv('APP_MODE', 'demo'),
            classifier=os.getenv('CLASSIFIER', 'fixture'),
            graph=os.getenv('GRAPH_ENGINE', 'python'),
            repository=os.getenv('PROTOCOL_REPOSITORY', 'json'),
            qdrant_url=os.getenv('QDRANT_URL', 'http://localhost:6333'),
            qdrant_key=os.getenv('QDRANT_READ_KEY', ''),
            groq_key=os.getenv('GROQ_API_KEY', ''),
            groq_model=os.getenv('GROQ_MODEL', 'openai/gpt-oss-20b'),
            allow_cloud=os.getenv('ALLOW_SYNTHETIC_CLOUD', '') == '1',
            session_db_path=os.getenv('SESSION_DB_PATH', str(ROOT / 'data' / 'sessions.db')),
            rate_limit_per_minute=int(os.getenv('RATE_LIMIT_PER_MINUTE', '0')),
            session_create_limit_per_minute=int(
                os.getenv('SESSION_CREATE_LIMIT_PER_MINUTE', '0')
            ),
            trust_proxy_headers=os.getenv('TRUST_PROXY_HEADERS', '') == '1',
            transcriber=os.getenv('TRANSCRIBER', 'fixture'),
            whisper_model=os.getenv('WHISPER_MODEL', 'small'),
            whisper_device=os.getenv('WHISPER_DEVICE', 'cpu'),
            whisper_compute_type=os.getenv('WHISPER_COMPUTE_TYPE', 'int8'),
            whisper_model_dir=os.getenv('WHISPER_MODEL_DIR', str(ROOT / 'data' / 'whisper')),
            whisper_max_audio_bytes=int(os.getenv('MAX_AUDIO_BYTES', str(MAX_AUDIO_BYTES))),
            whisper_timeout_seconds=float(os.getenv('TRANSCRIBE_TIMEOUT_SECONDS', '18.0')),
        )

    def validate(self) -> None:
        if self.mode != 'demo':
            raise ValueError('Sprint 1 limité à la simulation.')
        if not self.session_db_path.strip():
            raise ValueError('Chemin SQLite des sessions requis.')
        if self.rate_limit_per_minute < 0 or self.session_create_limit_per_minute < 0:
            raise ValueError('Limites de débit invalides.')
        if (
            self.classifier not in ('fixture', 'groq')
            or self.graph not in ('python', 'langgraph')
            or self.repository not in ('json', 'qdrant')
            or self.transcriber not in ('fixture', 'faster_whisper')
        ):
            raise ValueError('Configuration inconnue.')
        if not self.whisper_model.strip() or not self.whisper_compute_type.strip():
            raise ValueError('Configuration Whisper invalide.')
        if self.whisper_device not in ('cpu', 'cuda', 'auto'):
            raise ValueError('Périphérique Whisper invalide.')
        if (
            not 0 < self.whisper_max_audio_bytes <= MAX_AUDIO_BYTES
            or not math.isfinite(self.whisper_timeout_seconds)
            or self.whisper_timeout_seconds <= 0
        ):
            raise ValueError('Limites audio Whisper invalides.')
        if self.classifier == 'groq':
            if (
                not self.allow_cloud
                or not self.groq_key.strip()
                or self.groq_key.startswith('replace-')
            ):
                raise ValueError(
                    'Groq requiert une clé et une activation explicite des essais fictifs.'
                )
            if not self.groq_model.strip():
                raise ValueError('Modèle Groq requis.')
        if self.repository == 'qdrant':
            url = urlsplit(self.qdrant_url)
            if (
                url.scheme not in ('http', 'https')
                or not url.hostname
                or url.username is not None
                or url.query
                or url.fragment
            ):
                raise ValueError('Adresse Qdrant invalide.')
