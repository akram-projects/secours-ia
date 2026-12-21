import json, uuid
from typing import Literal
from pydantic import BaseModel, ConfigDict
import httpx
from .config import ROOT

COLLECTION = 'first_aid_sprint1'
class Node(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    kind: Literal['question','instruction','terminal']
    text: str
    yes: str | None = None
    no: str | None = None
    unknown: str | None = None
    next: str | None = None

class Protocol(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    id: str; version: str; language: Literal['fr']; approval: Literal['draft_simulation_only']; source: str; scope: str; entry: str
    nodes: dict[str,Node]

    def verify(self):
        assert self.entry in self.nodes
        for key, node in self.nodes.items():
            assert node.text.strip()
            if node.kind == 'question':
                assert all(x in self.nodes for x in (node.yes,node.no,node.unknown)) and node.next is None
            elif node.kind == 'instruction':
                assert node.next in self.nodes and not any((node.yes,node.no,node.unknown))
            else: assert not any((node.yes,node.no,node.unknown,node.next))
        reachable = set(); todo = [self.entry]
        while todo:
            key = todo.pop()
            if key in reachable: continue
            reachable.add(key); node = self.nodes[key]
            todo.extend(x for x in (node.yes,node.no,node.unknown,node.next) if x)
        assert reachable == set(self.nodes)
        return self

def load_protocol():
    return Protocol.model_validate_json((ROOT/'data/protocol.json').read_text()).verify()

def point_id(protocol, node_id):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f'{protocol.id}/{protocol.version}/{protocol.language}/{node_id}'))

def payload(protocol, node_id):
    n=protocol.nodes[node_id]
    return dict(protocol_id=protocol.id, version=protocol.version, language=protocol.language, approval=protocol.approval, source=protocol.source, node_id=node_id, kind=n.kind, text=n.text)

class JsonRepository:
    def __init__(self, protocol): self.protocol=protocol
    async def get(self, node_id): return payload(self.protocol,node_id)

class QdrantRepository:
    def __init__(self, protocol, url, key='', transport=None):
        self.protocol=protocol; self.url=url.rstrip('/'); self.headers={'api-key':key} if key else {}; self.transport=transport
    async def get(self, node_id):
        pid=point_id(self.protocol,node_id)
        async with httpx.AsyncClient(timeout=5, transport=self.transport, trust_env=False) as c:
            r=await c.get(f'{self.url}/collections/{COLLECTION}/points/{pid}',headers=self.headers); r.raise_for_status()
            result=r.json()['result']
        if str(result['id']) != pid or result['payload'] != payload(self.protocol,node_id):
            raise ValueError('Point non conforme au manifeste local')
        return result['payload']
