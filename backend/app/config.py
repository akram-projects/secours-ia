"""Application settings. Only explicit environment variables are consulted."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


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
        ):
            raise ValueError('Configuration inconnue.')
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
