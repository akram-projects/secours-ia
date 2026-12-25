import uuid
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import ROOT

COLLECTION = 'first_aid_sprint1'


class ProtocolModel(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)


class Node(ProtocolModel):
    kind: Literal['question', 'instruction', 'terminal']
    text: str
    contact: str | None = None
    yes: str | None = None
    no: str | None = None
    unknown: str | None = None
    next: str | None = None

    def targets(self):
        return tuple(t for t in (self.yes, self.no, self.unknown, self.next) if t is not None)


class SafetyRules(ProtocolModel):
    required_checks: tuple[str, ...] = Field(min_length=1)
    referral: str
    max_clarifications: int = Field(strict=True, ge=0, le=1)


class Protocol(ProtocolModel):
    id: str
    version: str
    language: Literal['fr']
    approval: Literal['draft_simulation_only']
    source: str
    scope: str
    entry: str
    safety: SafetyRules
    nodes: dict[str, Node]

    @model_validator(mode='after')
    def verify(self):
        if not all(value.strip() for value in (self.id, self.version, self.source, self.scope)):
            raise ValueError('Métadonnées du protocole incomplètes')

        referral = self.safety.referral
        if referral not in self.nodes or self.nodes[referral].kind != 'terminal':
            raise ValueError('Orientation terminale requise')
        checks = self.safety.required_checks
        if self.entry != checks[0] or self.entry not in self.nodes:
            raise ValueError('Évaluation initiale manquante')
        if not (self.nodes[self.entry].contact or '').strip():
            raise ValueError('Rappel des secours requis à l’entrée')

        for key, node in self.nodes.items():
            if not key.strip() or key == 'intake' or not node.text.strip():
                raise ValueError(f'Fiche vide ou identifiant réservé ({key})')
            if node.contact is not None and key != self.entry:
                raise ValueError(f'Rappel inattendu ({key})')
            if any(target not in self.nodes for target in node.targets()):
                raise ValueError(f'Destination inconnue ({key})')
            if node.kind == 'question':
                if (
                    node.yes in (None, key, node.no)
                    or node.no != referral
                    or node.unknown not in (key, referral)
                    or node.next is not None
                ):
                    raise ValueError(f'Transitions de question invalides ({key})')
            elif node.kind == 'instruction':
                if node.next is None or len(node.targets()) != 1:
                    raise ValueError(f'Transition de consigne invalide ({key})')
            elif node.targets():
                raise ValueError(f'Orientation non terminale ({key})')

        # The first instruction must follow every declared check, in order.
        expected = self.entry
        for key in checks:
            if key != expected or self.nodes[key].kind != 'question':
                raise ValueError(f'Étape obligatoire contournée ({key})')
            expected = self.nodes[key].yes
        if self.nodes[expected].kind != 'instruction':
            raise ValueError('La séquence des vérifications est incomplète')

        reachable = set()
        todo = [self.entry]
        while todo:
            key = todo.pop()
            if key not in reachable:
                reachable.add(key)
                todo.extend(self.nodes[key].targets())
        # A monitoring loop must ask a question before giving more instructions.
        for key in self.nodes:
            chain = set()
            while self.nodes[key].kind == 'instruction':
                if key in chain:
                    raise ValueError('Boucle de consignes sans réévaluation')
                chain.add(key)
                key = self.nodes[key].next
        if reachable != set(self.nodes):
            raise ValueError('Fiche inaccessible')
        return self


def load_protocol():
    return Protocol.model_validate_json((ROOT / 'data/protocol.json').read_text(encoding='utf-8'))


def point_id(protocol, node_id):
    name = f'{protocol.id}/{protocol.version}/{protocol.language}/{node_id}'
    return str(uuid.uuid5(uuid.NAMESPACE_URL, name))


def payload(protocol, node_id):
    node = protocol.nodes[node_id]
    record = {
        'protocol_id': protocol.id,
        'version': protocol.version,
        'language': protocol.language,
        'approval': protocol.approval,
        'source': protocol.source,
        'node_id': node_id,
        'kind': node.kind,
        'text': node.text,
    }
    if node.contact is not None:
        record['contact'] = node.contact
    return record


def verified_record(protocol, node_id, result):
    expected = payload(protocol, node_id)
    if result.get('id') != point_id(protocol, node_id) or result.get('payload') != expected:
        raise ValueError(f'Point non conforme au manifeste local ({node_id})')
    return result['payload']


class JsonRepository:
    def __init__(self, protocol):
        self.protocol = protocol

    async def get(self, node_id):
        return payload(self.protocol, node_id)


class QdrantRepository:
    def __init__(self, protocol, url, key='', transport=None):
        self.protocol = protocol
        self.url = url.rstrip('/')
        self.headers = {'api-key': key} if key else {}
        self.transport = transport

    async def get(self, node_id):
        pid = point_id(self.protocol, node_id)
        async with httpx.AsyncClient(
            timeout=5, transport=self.transport, trust_env=False
        ) as client:
            response = await client.get(
                f'{self.url}/collections/{COLLECTION}/points/{pid}', headers=self.headers
            )
            response.raise_for_status()
            return verified_record(self.protocol, node_id, response.json()['result'])
