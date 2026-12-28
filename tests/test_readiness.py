"""Readiness probes use local fakes or simulated transports. No live inference."""

import asyncio
import json

import httpx
import pytest
import app.main as main
from app import health
from app.classifier import FixtureClassifier, RemoteClassifier
from app.config import Settings
from app.main import create_app
from app.protocol import (
    JsonRepository,
    QdrantRepository,
    load_protocol,
    load_protocols,
    payload,
    point_id,
)
from app.workflow import Workflow
from fastapi.testclient import TestClient

READY = '/api/health/ready'


@pytest.mark.parametrize('engine', ['langgraph', 'python'])
def test_local_dependencies(engine):
    if engine == 'langgraph':
        pytest.importorskip('langgraph.graph')
    with TestClient(create_app(Settings(graph=engine))) as client:
        r = client.get(READY)
        assert r.status_code == 200 and r.headers['cache-control'] == 'no-store'
        assert r.json() == {
            'status': 'ready',
            'clinical_ready': False,
            'checks': {'classifier': True, 'graph': True, 'repository': True},
        }


@pytest.mark.parametrize(
    'failure', ['none', 'model', 'auth', 'wrong_id', 'missing', 'duplicate', 'tampered', 'offline']
)
def test_readiness_checks_provider_catalog_and_all_cards_without_inference(failure, monkeypatch):
    s = Settings(
        classifier='groq',
        groq_key='private-groq',
        qdrant_key='private-read',
        allow_cloud=True,
        repository='qdrant',
    )
    protocol = load_protocol()
    protocols = load_protocols()
    records = {
        point_id(loaded, node_id): payload(loaded, node_id)
        for loaded in protocols
        for node_id in loaded.nodes
    }
    calls = []

    def groq(req):
        calls.append(req.url.path)
        assert req.method == 'GET' and req.url.path == '/openai/v1/models'
        assert req.headers['authorization'] == 'Bearer private-groq'
        assert 'api-key' not in req.headers and not req.content
        if failure == 'auth':
            return httpx.Response(401, json={'error': 'private'})
        model = 'other' if failure == 'model' else s.groq_model
        return httpx.Response(200, json={'data': [{'id': model}]})

    def qdrant(req):
        calls.append(req.url.path)
        assert req.method == 'POST' and req.url.path.endswith('/points')
        assert req.headers['api-key'] == 'private-read' and 'authorization' not in req.headers
        request = json.loads(req.content)
        assert set(request['ids']) in [
            {point_id(loaded, k) for k in loaded.nodes} for loaded in protocols
        ]
        points = [
            {'id': card_id, 'payload': records[card_id]} for card_id in request['ids']
        ]
        assert set(request) == {'ids', 'with_payload', 'with_vector'}
        assert request['with_payload'] is True and request['with_vector'] is False
        if failure == 'missing':
            points.pop()
        if failure == 'wrong_id':
            points[0]['id'] = 'private'
        if failure == 'duplicate':
            points.append(points[0])
        if failure == 'tampered':
            points[-1]['payload']['text'] = 'private'
        if failure == 'offline':
            raise httpx.ConnectError('private')
        return httpx.Response(200, json={'result': points[::-1]})

    def build_qdrant(p, url, key):
        return QdrantRepository(p, url, key, httpx.MockTransport(qdrant))

    monkeypatch.setattr(main, 'QdrantRepository', build_qdrant)
    classifier = RemoteClassifier(s, httpx.MockTransport(groq))
    repo = QdrantRepository(protocol, 'http://test', 'private-read', httpx.MockTransport(qdrant))
    with TestClient(create_app(s, classifier=classifier, repository=repo)) as client:
        assert client.get('/api/health').json()['dependency_checks'] == 'not_performed'
        assert calls == []
        r = client.get(READY)
        assert r.status_code == (200 if failure == 'none' else 503)
        assert 'private' not in r.text and 'session_id' not in r.text
        assert r.json()['checks'] == {
            'graph': True,
            'classifier': failure not in ('auth', 'model'),
            'repository': failure in ('none', 'auth', 'model'),
        }
        expected_qdrant_checks = 1 if failure in (
            'wrong_id',
            'missing',
            'duplicate',
            'tampered',
            'offline',
        ) else len(protocols)
        assert len(calls) == 1 + expected_qdrant_checks


@pytest.mark.asyncio
async def test_checks_run_concurrently_and_timeout_independently(monkeypatch):
    both_started = asyncio.Event()

    class First(FixtureClassifier):
        async def check(self):
            await both_started.wait()
            return True

    class Second(JsonRepository):
        async def check(self):
            both_started.set()
            await asyncio.Event().wait()

    p = load_protocol()
    monkeypatch.setattr(health, 'PROBE_TIMEOUT', 0.1)
    result = await asyncio.wait_for(health.readiness(Workflow(p, First(), Second(p), 'python')), 1)
    assert result.status == 'unavailable' and not result.checks.repository
    assert result.checks.classifier and result.checks.graph


def test_http_connections_are_closed_on_shutdown():
    class CountClose(httpx.MockTransport):
        closes = 0

        async def aclose(self):
            self.closes += 1
            await super().aclose()

    s = Settings(classifier='groq', groq_key='private', allow_cloud=True)
    transport = CountClose(lambda _: httpx.Response(200, json={'data': [{'id': s.groq_model}]}))
    with TestClient(create_app(s, classifier=RemoteClassifier(s, transport))) as c:
        for _ in range(2):
            assert c.get(READY).status_code == 200
        assert transport.closes == 0
    assert transport.closes == 1
