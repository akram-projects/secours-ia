import json
import os
import subprocess
import sys

import httpx
import pytest
from app import seed
from app.config import ROOT
from app.protocol import Protocol, load_protocol, load_protocols, payload, point_id
from pydantic import ValidationError


@pytest.mark.parametrize(
    'field,value',
    [
        ('version', '  '),
        ('entry', 'pressure'),
        ('entry', 'missing'),
        ('nodes.scene.text', '   '),
        ('nodes.scene.contact', None),
        ('nodes.object.contact', 'extra'),
        ('nodes.object.yes', 'missing'),
        ('nodes.adult.yes', 'pressure'),
        ('nodes.breathing.unknown', 'pressure'),
        ('nodes.object.no', 'pressure'),
        ('nodes.pressure.yes', 'monitor'),
        ('nodes.refer.next', 'scene'),
        ('nodes.monitor.unknown', 'maintain'),
        ('nodes.pressure.next', 'pressure'),
        ('nodes.monitor.yes', 'refer'),
        ('safety.max_clarifications', -1),
        ('safety.max_clarifications', True),
        ('safety.max_clarifications', 100),
        ('safety.referral', 'pressure'),
        ('safety.required_checks', ['scene']),
        ('safety.required_checks', []),
        ('nodes.unreachable', {'kind': 'terminal', 'text': 'Orpheline'}),
    ],
)
def test_invalid_manifest_rejected(field, value):
    raw = load_protocol().model_dump(mode='json')
    parent = raw
    *parts, last = field.split('.')
    for name in parts:
        parent = parent[name]
    parent[last] = value
    with pytest.raises(ValidationError):
        Protocol.model_validate(raw)


def test_optimized_python_still_validates():
    program = """
from app.protocol import load_protocol
p = load_protocol()
p.nodes['pressure'] = p.nodes['pressure'].model_copy(update={'text': ' '})
try:
    p.verify()
except ValueError:
    raise SystemExit(0)
raise SystemExit('Invalid manifest accepted')
"""
    subprocess.run(
        [sys.executable, '-O', '-c', program],
        cwd=ROOT,
        env={**os.environ, 'PYTHONPATH': str(ROOT)},
        check=True,
    )


@pytest.mark.parametrize('corruption', [None, 'id', 'contact'])
def test_seed_checks_the_id_and_entire_record(monkeypatch, corruption):
    protocol = load_protocol()
    protocols = load_protocols()
    stored = {}
    real_client = httpx.Client

    def handle(request):
        path = request.url.path
        if request.method == 'PUT':
            if path.endswith('/points'):
                stored.update({p['id']: p for p in json.loads(request.content)['points']})
            return httpx.Response(200)
        if '/points/' not in path:
            return httpx.Response(404)
        point = stored[path.split('/')[-1]]
        if point['payload']['node_id'] == protocol.entry:
            if corruption == 'id':
                point['id'] = 'mismatch'
            if corruption == 'contact':
                point['payload']['contact'] = 'wrong'
        return httpx.Response(200, json={'result': point})

    monkeypatch.setattr(
        seed.httpx, 'Client', lambda **kw: real_client(transport=httpx.MockTransport(handle), **kw)
    )
    if corruption:
        with pytest.raises(ValueError):
            seed.main()
    else:
        seed.main()
        assert len(stored) == sum(len(p.nodes) for p in protocols)
        for loaded in protocols:
            for node in loaded.nodes:
                assert stored[point_id(loaded, node)]['payload'] == payload(loaded, node)
