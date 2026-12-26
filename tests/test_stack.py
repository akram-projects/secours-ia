"""Exercise the deployed adapter combination in process, without network access."""

import json

import httpx
import pytest
from app.classifier import RemoteClassifier
from app.config import Settings
from app.main import create_app
from app.protocol import QdrantRepository, load_protocol, payload, point_id
from fastapi.testclient import TestClient


def test_langgraph_with_remote_adapters_outage_and_recovery():
    pytest.importorskip('langgraph.graph')
    settings = Settings(
        graph='langgraph',
        classifier='groq',
        allow_cloud=True,
        groq_key='synthetic',
        repository='qdrant',
    )
    protocol = load_protocol()
    points = {point_id(protocol, k): payload(protocol, k) for k in protocol.nodes}
    stages = []
    online = True

    def groq(request):
        prompt = json.loads(request.content)['messages'][-1]['content']
        stages.append(json.loads(prompt)['stage'])
        choice = {'finish_reason': 'stop', 'message': {'content': '{"label":"bleeding"}'}}
        return httpx.Response(200, json={'choices': [choice]})

    def qdrant(request):
        if not online:
            return httpx.Response(503)
        key = request.url.path.split('/')[-1]
        return httpx.Response(200, json={'result': {'id': key, 'payload': points[key]}})

    classifier = RemoteClassifier(settings, httpx.MockTransport(groq))
    repository = QdrantRepository(protocol, 'http://test', transport=httpx.MockTransport(qdrant))
    with TestClient(create_app(settings, classifier, repository)) as client:
        session = client.post('/api/sessions').json()
        path = '/api/sessions/' + session['session_id']

        def turn(action, text=''):
            body = {'revision': session['revision'], 'action': action, 'text': text}
            response = client.post(path + '/turn', json=body)
            assert response.status_code == 200
            session.update(response.json())
            return session['record']

        description = 'Un adulte saigne abondamment du bras'
        assert turn('message', description) == payload(protocol, 'scene')
        for node in ['adult', 'breathing', 'wound', 'object', 'pressure']:
            assert turn('yes') == payload(protocol, node)
        online = False
        assert turn('next') is None
        assert session['error_code'] == 'protocol_unavailable'
        assert session['paused'] and session['options'] == ['resume']
        assert client.get(path).json()['record'] is None
        online = True
        assert turn('resume') is None
        assert session['node'] == 'intake' and not session['error']
        assert turn('message', description) == payload(protocol, 'scene')
        assert stages == ['intake', 'intake']
