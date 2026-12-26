"""Concurrency, lifetime and public API guarantees for one in-memory worker."""

import asyncio

import httpx
import pytest
from app.classifier import FixtureClassifier
from app.config import Settings
from app.main import create_app
from app.models import Turn
from app.protocol import JsonRepository, load_protocol
from app.sessions import SessionError, SessionService
from app.workflow import Workflow
from fastapi.testclient import TestClient

MESSAGE = Turn(revision=0, action='message', text='Un adulte saigne beaucoup')


class Blocked(FixtureClassifier):
    def __init__(self):
        self.calls = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def classify(self, text, stage, question=''):
        self.calls += 1
        self.started.set()
        await self.release.wait()
        return 'bleeding'


def service(classifier=None, **kwargs):
    p = load_protocol()
    workflow = Workflow(p, classifier or FixtureClassifier(), JsonRepository(p), 'python')
    return SessionService(workflow, **kwargs)


@pytest.mark.asyncio
@pytest.mark.parametrize('engine', ['python', 'langgraph'])
async def test_duplicate_does_not_call_provider_twice(engine):
    if engine == 'langgraph':
        pytest.importorskip('langgraph.graph')
    blocked = Blocked()
    app = create_app(Settings(graph=engine), classifier=blocked)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url='http://test'
    ) as c:
        token = (await c.post('/api/sessions')).json()['session_id']
        path = f'/api/sessions/{token}/turn'
        first = asyncio.create_task(c.post(path, json=MESSAGE.model_dump()))
        try:
            await asyncio.wait_for(blocked.started.wait(), 2)
            duplicate = await asyncio.wait_for(c.post(path, json=MESSAGE.model_dump()), 2)
            assert duplicate.status_code == 409
            assert duplicate.json()['code'] == 'turn_in_progress'
            assert blocked.calls == 1
        finally:
            blocked.release.set()
        assert (await first).json()['node'] == 'scene'
        assert (await c.post(path, json=MESSAGE.model_dump())).json()['code'] == 'stale_revision'
        assert blocked.calls == 1


@pytest.mark.asyncio
async def test_capacity_expiration_and_turn_refresh():
    now = 0
    sessions = service(capacity=2, ttl=10, clock=lambda: now)
    a = sessions.create().session_id
    b = sessions.create().session_id
    with pytest.raises(SessionError, match='session_capacity'):
        sessions.create()
    now = 6
    await sessions.turn(a, MESSAGE)
    assert sessions.get(b).revision == 0
    now = 10
    sessions.create()
    with pytest.raises(SessionError, match='session_not_found'):
        sessions.get(b)
    assert sessions.get(a).revision == 1
    now = 16
    with pytest.raises(SessionError, match='session_not_found'):
        sessions.get(a)


@pytest.mark.asyncio
@pytest.mark.parametrize('event', ['delete', 'expire', 'cancel', 'pause', 'change'])
async def test_interrupted_turn_never_resurrects_or_locks_a_session(event):
    now = 0
    blocked = Blocked()
    sessions = service(blocked, ttl=10, clock=lambda: now)
    token = sessions.create().session_id
    task = asyncio.create_task(sessions.turn(token, MESSAGE))
    await asyncio.wait_for(blocked.started.wait(), 2)
    if event == 'delete':
        sessions.delete(token)
    elif event == 'expire':
        now = 10
    elif event == 'cancel':
        task.cancel()
    else:
        await sessions.turn(token, Turn(revision=0, action=event))
    blocked.release.set()
    if event == 'cancel':
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (await sessions.turn(token, MESSAGE)).node == 'scene'
    elif event in ('delete', 'expire'):
        with pytest.raises(SessionError, match='session_not_found'):
            await task
        with pytest.raises(SessionError, match='session_not_found'):
            sessions.get(token)
    else:
        with pytest.raises(SessionError, match='stale_revision'):
            await task
        view = sessions.get(token)
        assert view.revision == 1 and view.record is None and view.paused == (event == 'pause')


def test_errors_and_session_views_do_not_echo_inputs():
    with TestClient(create_app(Settings())) as c:
        start = c.post('/api/sessions').json()
        token = start.pop('session_id')
        path = '/api/sessions/' + token
        assert c.get(path).json() == start
        for data, status, code in [
            ({'revision': 0, 'action': 'message', 'text': 'private' * 100}, 422, 'invalid_request'),
            ({'revision': 0, 'action': 'next', 'private': 'x'}, 422, 'invalid_request'),
            ({'revision': 0, 'action': 'next'}, 409, 'invalid_action'),
            ({'revision': 1, 'action': 'pause'}, 409, 'stale_revision'),
        ]:
            r = c.post(path + '/turn', json=data)
            assert r.status_code == status and r.json()['code'] == code
            assert set(r.json()) == {'code', 'detail'}
            assert r.headers['cache-control'] == 'no-store'
            assert 'private' not in r.text and token not in r.text
        assert c.get(path).json() == start
        r = c.post(path + '/turn', json={'revision': 0, 'action': 'message', 'text': 'private'})
        assert r.status_code == 200 and r.json()['error_code'] is None
        assert 'private' not in c.get(path).text
        assert c.delete(path).status_code == 204
        assert c.get(path).json()['code'] == 'session_not_found'


def test_documented_api_shapes():
    paths = create_app(Settings()).openapi()['paths']
    schemas = paths['/api/sessions/{token}/turn']['post']['responses']
    for status, model in [
        ('200', 'SessionView'),
        ('404', 'ApiError'),
        ('409', 'ApiError'),
        ('422', 'ApiError'),
    ]:
        assert schemas[status]['content']['application/json']['schema']['$ref'].endswith(
            '/' + model
        )
    assert '503' in paths['/api/health/ready']['get']['responses']


@pytest.mark.parametrize(
    'provider,code',
    [
        ('invalid', 'protocol_mismatch'),
        ('offline', 'protocol_unavailable'),
        ('classifier', 'classifier_unavailable'),
    ],
)
def test_provider_error_is_distinguishable_without_disclosing_raw_error(provider, code):
    class Broken(JsonRepository):
        async def get(self, node_id):
            if provider == 'offline':
                raise TimeoutError('private')
            return {'text': 'private'}

    class Unavailable(FixtureClassifier):
        async def classify(self, *args):
            raise ValueError('private')

    classifier = Unavailable() if provider == 'classifier' else FixtureClassifier()
    with TestClient(
        create_app(Settings(), classifier=classifier, repository=Broken(load_protocol()))
    ) as c:
        token = c.post('/api/sessions').json()['session_id']
        path = '/api/sessions/' + token
        result = c.post(path + '/turn', json=MESSAGE.model_dump())
        view = result.json()
        assert result.status_code == 200 and 'private' not in result.text
        assert view['error'] and view['error_code'] == code
        assert view['record'] is None and view['paused'] == (provider != 'classifier')
        assert view == c.get(path).json()
