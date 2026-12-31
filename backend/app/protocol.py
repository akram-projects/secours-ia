import asyncio
import uuid
from collections.abc import Mapping
from typing import Literal, Self, cast
from typing import Protocol as Interface

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import ROOT
from .http_client import HttpAdapter
from .models import Language, Record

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

    def target(self, branch: Literal['yes', 'no', 'unknown', 'next']) -> str:
        destination: str | None = getattr(self, branch)
        if destination is None:
            raise ValueError('Branche non définie')
        return destination

    def targets(self) -> tuple[str, ...]:
        return tuple(t for t in (self.yes, self.no, self.unknown, self.next) if t is not None)


class SafetyRules(ProtocolModel):
    required_checks: tuple[str, ...] = Field(min_length=1)
    referral: str
    # Questions whose 'no' may lead somewhere other than the referral.
    branches: tuple[str, ...] = ()
    max_clarifications: int = Field(strict=True, ge=0, le=1)


Emergency = Literal['bleeding', 'cardiac_arrest', 'choking']


class Protocol(ProtocolModel):
    emergency: Emergency = 'bleeding'
    id: str
    version: str
    language: Language
    approval: Literal['draft_simulation_only']
    source: str
    scope: str
    entry: str
    safety: SafetyRules
    nodes: dict[str, Node]

    @model_validator(mode='after')
    def verify(self) -> Self:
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
                    or node.no is None
                    or (node.no != referral and key not in self.safety.branches)
                    or node.unknown not in (key, referral)
                    or node.next is not None
                ):
                    raise ValueError(f'Transitions de question invalides ({key})')
            elif node.kind == 'instruction':
                if node.next is None or len(node.targets()) != 1:
                    raise ValueError(f'Transition de consigne invalide ({key})')
            elif node.targets():
                raise ValueError(f'Orientation non terminale ({key})')

        for key in self.safety.branches:
            if key in checks or key not in self.nodes or self.nodes[key].kind != 'question':
                raise ValueError(f'Branchement invalide ({key})')

        # The first instruction must follow every declared check, in order.
        expected = self.entry
        for key in checks:
            if key != expected or self.nodes[key].kind != 'question':
                raise ValueError(f'Étape obligatoire contournée ({key})')
            expected = self.nodes[key].target('yes')
        if expected not in self.safety.branches and self.nodes[expected].kind != 'instruction':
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
                key = self.nodes[key].target('next')
        if reachable != set(self.nodes):
            raise ValueError('Fiche inaccessible')
        return self


def load_protocol() -> Protocol:
    return Protocol.model_validate_json((ROOT / 'data/protocol.json').read_text(encoding='utf-8'))


def index_protocols(protocols: tuple[Protocol, ...]) -> dict[Language, dict[Emergency, Protocol]]:
    """Allow translated text only when identifiers, provenance and routing agree."""
    catalog: dict[Language, dict[Emergency, Protocol]] = {}
    for p in protocols:
        books = catalog.setdefault(p.language, {})
        if p.emergency in books or any(other.id == p.id for other in books.values()):
            raise ValueError('Protocole en double pour cette langue')
        books[p.emergency] = p
    if 'fr' not in catalog:
        raise ValueError('Catalogue français de référence manquant')
    for p in protocols:
        if p.language == 'fr':
            continue
        original = catalog['fr'].get(p.emergency)
        if original is None or (
            p.id != original.id or p.version != original.version or p.source != original.source
            or p.entry != original.entry or p.safety != original.safety
            or p.nodes.keys() != original.nodes.keys()
        ):
            raise ValueError('Traduction incompatible avec le protocole français')
        for key, node in p.nodes.items():
            reference = original.nodes[key]
            if node.kind != reference.kind or node.targets() != reference.targets():
                raise ValueError(f'Transitions différentes dans la traduction ({key})')
    return catalog


def load_protocols() -> tuple[Protocol, ...]:
    """Load every variant for ingestion. Keep the French reference set first."""
    protocols = tuple(
        Protocol.model_validate_json(path.read_text(encoding='utf-8'))
        for path in sorted((ROOT / 'data').glob('*.json'))
    )
    index_protocols(protocols)
    return tuple(sorted(protocols, key=lambda p: p.language != 'fr'))


def point_id(protocol: Protocol, node_id: str) -> str:
    name = f'{protocol.id}/{protocol.version}/{protocol.language}/{node_id}'
    return str(uuid.uuid5(uuid.NAMESPACE_URL, name))


def payload(protocol: Protocol, node_id: str) -> Record:
    node = protocol.nodes[node_id]
    record: Record = {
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


class ProtocolMismatch(ValueError):
    """A remote card differs from the local simulation manifest."""


def verified_record(protocol: Protocol, node_id: str, result: object) -> Record:
    expected = payload(protocol, node_id)
    if (
        not isinstance(result, Mapping)
        or result.get('id') != point_id(protocol, node_id)
        or result.get('payload') != expected
    ):
        raise ProtocolMismatch(f'Point non conforme au manifeste local ({node_id})')
    return cast(Record, result['payload'])


class Repository(Interface):
    async def get(self, node_id: str) -> Record: ...
    async def check(self) -> bool: ...


class JsonRepository:
    def __init__(self, protocol: Protocol) -> None:
        self.protocol = protocol

    async def get(self, node_id: str) -> Record:
        return payload(self.protocol, node_id)

    async def check(self) -> bool:
        Protocol.model_validate(self.protocol.model_dump())
        return True


class QdrantRepository(HttpAdapter):
    def __init__(
        self,
        protocol: Protocol,
        url: str,
        key: str = '',
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(timeout=5, transport=transport)
        self.protocol = protocol
        self._points = f'{url.rstrip("/")}/collections/{COLLECTION}/points'
        self._headers = {'api-key': key} if key else {}

    async def get(self, node_id: str) -> Record:
        pid = point_id(self.protocol, node_id)
        async with asyncio.timeout(5), self.client() as client:
            response = await client.get(f'{self._points}/{pid}', headers=self._headers)
            response.raise_for_status()
            return verified_record(self.protocol, node_id, response.json()['result'])

    async def check(self) -> bool:
        """Read every expected ID in one batch, accepting arbitrary point order."""
        expected = {point_id(self.protocol, k): k for k in self.protocol.nodes}
        async with self.client() as client:
            response = await client.post(
                self._points,
                headers=self._headers,
                json={'ids': list(expected), 'with_payload': True, 'with_vector': False},
            )
            response.raise_for_status()
            for point in response.json()['result']:
                key = expected.pop(point['id'], None)
                if key is None:
                    return False
                verified_record(self.protocol, key, point)
            return not expected
