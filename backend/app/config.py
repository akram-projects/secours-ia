import os
from dataclasses import dataclass, field
from pathlib import Path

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

    @classmethod
    def env(cls):
        return cls(mode=os.getenv('APP_MODE','demo'), classifier=os.getenv('CLASSIFIER','fixture'), graph=os.getenv('GRAPH_ENGINE','python'), repository=os.getenv('PROTOCOL_REPOSITORY','json'), qdrant_url=os.getenv('QDRANT_URL','http://localhost:6333'), qdrant_key=os.getenv('QDRANT_READ_KEY',''), groq_key=os.getenv('GROQ_API_KEY',''), groq_model=os.getenv('GROQ_MODEL','openai/gpt-oss-20b'), allow_cloud=os.getenv('ALLOW_SYNTHETIC_CLOUD','')=='1')

    def validate(self):
        if self.mode != 'demo': raise ValueError('Sprint 1: simulation uniquement, aucun mode clinique.')
        if self.classifier not in ('fixture','groq') or self.graph not in ('python','langgraph') or self.repository not in ('json','qdrant'): raise ValueError('Configuration inconnue.')
        if self.classifier == 'groq':
            if not self.allow_cloud or not self.groq_key.strip() or self.groq_key.startswith('replace-'):
                raise ValueError('Groq: clé et activation explicite des essais fictifs requises.')
            if not self.groq_model.strip(): raise ValueError('Groq: modèle requis.')

ROOT = Path(__file__).resolve().parents[1]
