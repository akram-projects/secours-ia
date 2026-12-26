"""API errors must remain predictable even with the PWA mounted at the root."""

import logging

import pytest
from app.config import Settings
from app.main import create_app
from app.workflow import Workflow
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    with TestClient(create_app(Settings())) as client:
        yield client


@pytest.mark.parametrize(
    'method,path,status,code,allow',
    [
        ('GET', '/api', 404, 'route_not_found', None),
        ('POST', '/api/missing', 404, 'route_not_found', None),
        ('POST', '/api/health', 405, 'method_not_allowed', 'GET'),
        ('GET', '/api/sessions', 405, 'method_not_allowed', 'POST'),
        ('GET', '/api/sessions/private/turn', 405, 'method_not_allowed', 'POST'),
    ],
)
def test_api_routing_errors(client, method, path, status, code, allow):
    response = client.request(method, path)
    assert response.status_code == status
    assert response.headers.get('allow') == allow
    assert response.headers['cache-control'] == 'no-store'
    assert response.json()['code'] == code and response.json()['detail']
    assert 'private' not in response.text


def test_static_file_errors_are_unchanged(client):
    response = client.get('/missing.css')
    assert response.status_code == 404
    assert 'code' not in response.json()


def test_unexpected_failure_is_redacted_and_releases_the_turn(client, monkeypatch, caplog):
    session = client.post('/api/sessions').json()
    token = session.pop('session_id')
    path = f'/api/sessions/{token}'
    turn = {'revision': 0, 'action': 'message', 'text': 'private description'}

    async def fail(self, state, action, text):
        raise RuntimeError(f'{token} {text}')

    with monkeypatch.context() as patch, caplog.at_level(logging.ERROR):
        patch.setattr(Workflow, 'run', fail)
        response = client.post(path + '/turn', json=turn)

    assert response.status_code == 500
    assert response.json() == {
        'code': 'internal_error',
        'detail': 'Service temporairement indisponible.',
    }
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert 'RuntimeError' in caplog.text
    assert token not in caplog.text and turn['text'] not in caplog.text
    assert client.get(path).json() == session
    assert client.post(path + '/turn', json=turn).json()['revision'] == 1
