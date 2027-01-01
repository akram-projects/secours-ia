"""Deployment safeguards exercised without a network, real credentials or devices."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.rate_limit import SlidingWindowLimiter
from app.sessions import SessionService


def test_limits_are_independent_and_expire_at_the_window_boundary():
    now = 10.0
    limiter = SlidingWindowLimiter(
        general_rpm=2, session_create_rpm=1, clock=lambda: now, max_keys=3
    )
    assert limiter.allow('a', bucket='session_create')
    assert not limiter.allow('a', bucket='session_create')
    assert limiter.allow('a', bucket='api')
    assert limiter.allow('a', bucket='api')
    assert not limiter.allow('a', bucket='api')
    assert limiter.allow('b', bucket='api')
    # A full table must not evict an active client's history.
    assert not limiter.allow('c', bucket='api')
    assert not limiter.allow('a', bucket='session_create')
    now += 60
    assert limiter.allow('c', bucket='api')
    assert limiter.allow('a', bucket='session_create')


@pytest.mark.parametrize('trusted', [False, True])
def test_api_quota_and_proxy_identity(trusted):
    settings = Settings(
        rate_limit_per_minute=1, session_create_limit_per_minute=1, trust_proxy_headers=trusted
    )
    with TestClient(create_app(settings)) as client:
        client.headers['X-Real-IP'] = '192.0.2.1'
        created = client.post('/api/sessions')
        assert created.status_code == 201
        path = '/api/sessions/' + created.json()['session_id']
        assert client.get(path).status_code == 200
        for response in (client.post('/api/sessions'), client.get(path)):
            assert response.status_code == 429
            assert response.json()['code'] == 'rate_limited'
            assert response.headers['cache-control'] == 'no-store'
            assert int(response.headers['retry-after']) > 0
        assert client.get('/api/health').status_code == 200
        client.headers['X-Real-IP'] = '192.0.2.2'
        assert client.get(path).status_code == (200 if trusted else 429)


def test_invalid_proxy_addresses_do_not_create_new_buckets():
    with TestClient(create_app(Settings(rate_limit_per_minute=1, trust_proxy_headers=True))) as c:
        assert c.get('/api/missing', headers={'X-Real-IP': 'invalid'}).status_code == 404
        assert c.get('/api/missing', headers={'X-Real-IP': 'another'}).status_code == 429


@pytest.mark.parametrize('invalid', ['short', 'a' * 42, 'x' * 44, '.' * 43])
def test_malformed_session_never_opens_a_transaction(monkeypatch, invalid):
    def unexpected(*args):
        raise AssertionError('unexpected database access')

    with TestClient(create_app(Settings())) as c:
        monkeypatch.setattr(SessionService, '_tx', unexpected)
        path = '/api/sessions/' + invalid
        turn = {'revision': 0, 'action': 'message', 'text': 'test'}
        responses = [
            c.get(path), c.get(path + '/bilan'), c.get(path + '/location'),
            c.put(path + '/location', json={'confirmed': True, 'address': 'test'}),
            c.post(path + '/gestures', json={'node_id': 'test', 'performed': True}),
            c.post(path + '/turn', json=turn),
        ]
        assert all(r.status_code == 404 and r.json()['code'] == 'session_not_found'
                   for r in responses)
        assert c.delete(path).status_code == 204


def test_api_errors_and_server_logs_omit_session_location_text_and_audio(monkeypatch, caplog):
    settings = Settings(groq_key='fiction-provider', qdrant_key='fiction-storage')

    class Unavailable:
        async def transcribe(self, audio, language):
            raise RuntimeError(audio.decode())

    def fail(*args):
        raise RuntimeError('fiction-provider fiction-storage fiction-location')

    with TestClient(create_app(settings, transcriber=Unavailable())) as c:
        token = c.post('/api/sessions').json()['session_id']
        path = '/api/sessions/' + token
        monkeypatch.setattr(SessionService, 'get_bilan', fail)
        with caplog.at_level(logging.WARNING):
            responses = [
                c.put(path + '/location', json={
                    'latitude': 12.34567, 'address': 'fiction-location', 'confirmed': True,
                }),
                c.post(path + '/turn', json={
                    'revision': 5, 'action': 'message', 'text': 'fiction-message',
                }),
                c.post(path + '/gestures', json={'node_id': 'fiction-gesture'}),
                c.get(path + '/bilan'),
            ]
            for route, field in [('transcriptions', 'audio'), ('transcribe', 'file')]:
                responses.append(c.post('/api/' + route, files={
                    field: ('fiction-name.wav', b'fiction-audio', 'audio/wav'),
                }))
        assert [r.status_code for r in responses] == [422, 409, 422, 500, 500, 500]
        for response in responses:
            assert set(response.json()) == {'code', 'detail'}
            assert response.headers['cache-control'] == 'no-store'
            assert response.headers['referrer-policy'] == 'no-referrer'
            assert response.headers['x-frame-options'] == 'DENY'
            assert 'microphone=(self)' in response.headers['permissions-policy']
        output = caplog.text + repr(settings) + ''.join(r.text for r in responses)
        assert not any(value in output for value in (token, 'fiction-', '12.34567'))
