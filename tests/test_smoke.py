"""Exercise the manual deployment check entirely in process."""

import traceback

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from scripts.live_smoke import exercise, request


def test_deployment_check_with_local_simulation():
    with TestClient(create_app(Settings())) as client:
        exercise(client, 'fixture', 'python', 'json')


@pytest.mark.parametrize('failure', ['status', 'transport', 'json', 'delete'])
def test_deployment_errors_omit_path_and_contents(failure):
    def handle(req):
        if failure == 'transport':
            raise httpx.ConnectError(str(req.url))
        status = 200 if failure == 'json' else 503
        return httpx.Response(status, text='private-response')

    with httpx.Client(base_url='https://test', transport=httpx.MockTransport(handle)) as client:
        path = '/api/sessions/private-path'
        try:
            method = 'DELETE' if failure == 'delete' else 'GET'
            request(client, method, path)
        except RuntimeError:
            trace = traceback.format_exc()
            assert 'private-path' not in trace and 'private-response' not in trace
        else:
            raise AssertionError('Expected a redacted failure')
