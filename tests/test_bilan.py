"""Location registration, witness-declared gestures and structured first-aid report (S2-04)."""

import asyncio
import sqlite3

import httpx
import pytest
from app.classifier import FixtureClassifier
from app.config import Settings
from app.main import create_app
from app.models import LocationInput, Turn
from app.protocol import JsonRepository, Protocol, load_protocol
from app.sessions import SessionError, SessionService
from app.workflow import Workflow
from fastapi.testclient import TestClient

BLEEDING = 'Un adulte saigne abondamment du bras'


def _choking_protocol() -> Protocol:
    return Protocol.model_validate(
        {
            'emergency': 'choking',
            'id': 'test_choking',
            'version': '0.1',
            'language': 'fr',
            'approval': 'draft_simulation_only',
            'source': 'test',
            'scope': 'test',
            'entry': 'scene',
            'safety': {
                'required_checks': ['scene'],
                'referral': 'refer',
                'max_clarifications': 1,
            },
            'nodes': {
                'scene': {
                    'kind': 'question',
                    'text': 'La scène est-elle sûre ?',
                    'contact': 'Contactez les secours.',
                    'yes': 'slaps',
                    'no': 'refer',
                    'unknown': 'scene',
                },
                'slaps': {
                    'kind': 'instruction',
                    'text': 'Donnez cinq claques dans le dos.',
                    'next': 'refer',
                },
                'refer': {'kind': 'terminal', 'text': 'Contactez les secours.'},
            },
        }
    )


def _turn(client: TestClient, path: str, revision: int, action: str, text: str = '') -> dict:
    r = client.post(path + '/turn', json={'revision': revision, 'action': action, 'text': text})
    assert r.status_code == 200, r.text
    return r.json()


def test_location_lifecycle_validation_and_persistence(tmp_path):
    db_path = tmp_path / 'sessions.db'
    settings = Settings(session_db_path=str(db_path))

    with TestClient(create_app(settings)) as c1:
        token = c1.post('/api/sessions').json()['session_id']
        other = c1.post('/api/sessions').json()['session_id']
        path = f'/api/sessions/{token}'

        initial = c1.get(path + '/location')
        assert initial.status_code == 200
        assert initial.headers['cache-control'] == 'no-store'
        assert initial.json()['status'] == 'unknown' and not initial.json()['confirmed']

        gps = c1.put(
            path + '/location',
            json={'latitude': 33.5731, 'longitude': -7.5898, 'accuracy_m': 12.5},
        )
        assert gps.status_code == 200
        assert gps.json()['status'] == 'confirmed'
        assert gps.json()['source'] == 'gps'
        assert gps.json()['confirmed'] is True

        combined = c1.put(
            path + '/location',
            json={
                'latitude': 33.5731,
                'longitude': -7.5898,
                'address': '  12 Rue Test  ',
                'landmark': '  Face pharmacie  ',
            },
        )
        assert combined.status_code == 200
        assert combined.json()['source'] == 'gps_and_manual'
        assert combined.json()['address'] == '12 Rue Test'
        assert combined.json()['landmark'] == 'Face pharmacie'

        # Saving location does not advance or break session revision, and stays isolated.
        assert c1.get(path).json()['revision'] == 0
        assert c1.get(f'/api/sessions/{other}/location').json()['status'] == 'unknown'

        for bad in [
            {},
            {'latitude': 33.5},
            {'longitude': -7.5},
            {'latitude': 95.0, 'longitude': 0.0},
            {'accuracy_m': 10.0},
            {'address': '   ', 'landmark': ''},
            {'address': '12 Rue secrete', 'confirmed': False},
            {'address': '12 Rue secrete', 'extra': 'bad'},
        ]:
            err = c1.put(path + '/location', json=bad)
            assert err.status_code == 422
            assert err.json()['code'] == 'invalid_request'
            assert 'secrete' not in err.text

    with TestClient(create_app(settings)) as c2:
        restored = c2.get(path + '/location')
        assert restored.status_code == 200
        assert restored.json()['source'] == 'gps_and_manual'
        assert restored.json()['address'] == '12 Rue Test'


def test_bilan_unknowns_pending_and_instruction_truthfulness():
    protocol = load_protocol()
    with TestClient(create_app(Settings())) as c:
        token = c.post('/api/sessions').json()['session_id']
        path = f'/api/sessions/{token}'

        empty = c.get(path + '/bilan').json()
        assert empty['clinical_ready'] is False
        assert empty['session_status'] == 'active'
        assert empty['location']['status'] == 'unknown'
        assert empty['incident']['status'] == 'unknown'
        assert empty['incident']['label'] == 'Inconnu'
        assert empty['confirmed_observations'] == []
        assert empty['declared_actions']['status'] == 'none_declared'
        assert empty['declared_actions']['items'] == []
        assert empty['care_status']['code'] == 'no_professional_guidance'

        # Pending interpretation and 'unknown' answer must not count as confirmed observations.
        s = _turn(c, path, 0, 'message', BLEEDING)
        s = _turn(c, path, s['revision'], 'message', 'oui')
        assert s['pending'] == 'yes'
        assert c.get(path + '/bilan').json()['confirmed_observations'] == []

        s = _turn(c, path, s['revision'], 'confirm')
        s = _turn(c, path, s['revision'], 'unknown')
        bilan = c.get(path + '/bilan').json()
        assert len(bilan['confirmed_observations']) == 1
        assert bilan['confirmed_observations'][0] == {
            'emergency': 'bleeding',
            'node_id': 'scene',
            'question': protocol.nodes['scene'].text,
            'answer': 'yes',
        }

        # Complete all checks and advance across instructions via 'next':
        # displayed/skipped instructions must NEVER count as performed gestures.
        for action in ('yes', 'yes', 'yes', 'yes', 'next', 'next'):
            s = _turn(c, path, s['revision'], action)
        assert s['node'] == 'monitor'
        mid = c.get(path + '/bilan').json()
        assert mid['declared_actions']['status'] == 'none_declared'
        assert mid['declared_actions']['items'] == []

        # Non-instruction nodes or invalid declarations are rejected.
        assert c.post(path + '/gestures', json={'node_id': 'scene'}).status_code == 409
        assert c.post(path + '/gestures', json={'node_id': 'refer'}).status_code == 409
        assert c.post(path + '/gestures', json={'node_id': 'unknown_node'}).status_code == 409

        # Explicit witness gesture declaration is recorded.
        g = c.post(path + '/gestures', json={'node_id': 'pressure'})
        assert g.status_code == 201
        assert g.json()['node_id'] == 'pressure'
        assert g.json()['text'] == protocol.nodes['pressure'].text

        after = c.get(path + '/bilan').json()
        assert after['declared_actions']['status'] == 'declared'
        assert len(after['declared_actions']['items']) == 1
        assert after['declared_actions']['items'][0]['node_id'] == 'pressure'


def test_bilan_accessible_across_pause_relay_terminal_and_closure(tmp_path):
    db_path = tmp_path / 'sessions.db'
    settings = Settings(session_db_path=str(db_path))

    with TestClient(create_app(settings)) as c1:
        token = c1.post('/api/sessions').json()['session_id']
        path = f'/api/sessions/{token}'
        s = _turn(c1, path, 0, 'message', BLEEDING)
        s = _turn(c1, path, s['revision'], 'yes')
        assert c1.put(path + '/location', json={'landmark': 'Devant le lycée'}).status_code == 200
        assert c1.post(path + '/gestures', json={'node_id': 'pressure'}).status_code == 201

        for action, expected_status, expected_code in [
            ('pause', 'paused', 'call_in_progress_unknown_outcome'),
            ('operator', 'paused', 'operator_guided'),
            ('on_site', 'paused', 'on_site_care'),
            ('close', 'closed', 'closed'),
        ]:
            s = _turn(c1, path, s['revision'], action)
            bilan = c1.get(path + '/bilan')
            assert bilan.status_code == 200
            data = bilan.json()
            assert data['session_status'] == expected_status
            assert data['care_status']['code'] == expected_code
            assert data['location']['landmark'] == 'Devant le lycée'
            assert data['incident']['type'] == 'bleeding'
            assert len(data['confirmed_observations']) == 1
            assert len(data['declared_actions']['items']) == 1

        # Closed session cannot be mutated, but bilan and location remain readable.
        assert c1.put(path + '/location', json={'address': 'Autre'}).status_code == 409
        assert c1.post(path + '/gestures', json={'node_id': 'maintain'}).status_code == 409

    # Survives server restart while closed, until deleted or expired.
    with TestClient(create_app(settings)) as c2:
        bilan = c2.get(path + '/bilan')
        assert bilan.status_code == 200 and bilan.json()['session_status'] == 'closed'
        assert c2.delete(path).status_code == 204
        assert c2.get(path + '/bilan').status_code == 404
        assert c2.get(path + '/location').status_code == 404


def test_bilan_on_terminal_referral_and_multi_protocol():
    bleeding = load_protocol()
    choking = _choking_protocol()
    flow = Workflow(
        bleeding,
        FixtureClassifier(),
        JsonRepository(bleeding),
        'python',
        ((choking, JsonRepository(choking)),),
    )
    now = 50.0
    sessions = SessionService(flow, ttl=100, clock=lambda: now)
    token = sessions.create().session_id

    async def run_flow():
        v = await sessions.turn(token, Turn(revision=0, action='message', text='Un adulte s’étouffe'))
        v = await sessions.turn(token, Turn(revision=v.revision, action='no'))
        return v

    view = asyncio.run(run_flow())
    assert view.node == 'refer'
    bilan = sessions.get_bilan(token)
    assert bilan.incident.type == 'choking'
    assert bilan.incident.protocol_id == 'test_choking'
    assert bilan.care_status.code == 'referred_no_confirmed_relay'

    now = 200.0
    with pytest.raises(SessionError, match='session_not_found'):
        sessions.get_bilan(token)


@pytest.mark.asyncio
async def test_location_update_does_not_conflict_with_in_flight_turn():
    class Slow(FixtureClassifier):
        def __init__(self):
            self.started = asyncio.Event()
            self.release = asyncio.Event()

        async def classify(self, text, stage, question=''):
            self.started.set()
            await self.release.wait()
            return 'bleeding'

    slow = Slow()
    app = create_app(Settings(), classifier=slow)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url='http://test'
    ) as client:
        token = (await client.post('/api/sessions')).json()['session_id']
        turn_task = asyncio.create_task(
            client.post(
                f'/api/sessions/{token}/turn',
                json={'revision': 0, 'action': 'message', 'text': BLEEDING},
            )
        )
        try:
            await asyncio.wait_for(slow.started.wait(), 2)
            loc = await client.put(
                f'/api/sessions/{token}/location',
                json={'address': '5 Avenue Mohammed V'},
            )
            assert loc.status_code == 200
        finally:
            slow.release.set()
        turn_res = await turn_task
        assert turn_res.status_code == 200 and turn_res.json()['node'] == 'scene'
        bilan = await client.get(f'/api/sessions/{token}/bilan')
        assert bilan.status_code == 200
        assert bilan.json()['location']['address'] == '5 Avenue Mohammed V'
        assert bilan.json()['incident']['type'] == 'bleeding'


def test_sqlite_migrates_legacy_sessions_table_and_openapi_contracts(tmp_path):
    db_path = tmp_path / 'legacy.db'
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE sessions (
                token_hash TEXT PRIMARY KEY,
                protocol_id TEXT NOT NULL,
                protocol_version TEXT NOT NULL,
                node TEXT NOT NULL,
                paused INTEGER NOT NULL,
                pending TEXT,
                revision INTEGER NOT NULL,
                clarifications INTEGER NOT NULL,
                view_json TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                running_action TEXT,
                running_id TEXT
            )
            """
        )
        conn.commit()

    protocol = load_protocol()
    sessions = SessionService(
        Workflow(protocol, FixtureClassifier(), JsonRepository(protocol), 'python'),
        db_path=db_path,
    )
    try:
        token = sessions.create().session_id
        saved = sessions.set_location(token, LocationInput(address='10 Rue Atlas'))
        assert saved.address == '10 Rue Atlas'
        assert sessions.get_bilan(token).location.address == '10 Rue Atlas'
    finally:
        sessions.close()

    paths = create_app(Settings()).openapi()['paths']
    assert paths['/api/sessions/{token}/location']['put']['responses']['200']['content'][
        'application/json'
    ]['schema']['$ref'].endswith('/LocationView')
    assert paths['/api/sessions/{token}/location']['get']['responses']['200']['content'][
        'application/json'
    ]['schema']['$ref'].endswith('/LocationView')
    assert paths['/api/sessions/{token}/gestures']['post']['responses']['201']['content'][
        'application/json'
    ]['schema']['$ref'].endswith('/DeclaredGesture')
    assert paths['/api/sessions/{token}/bilan']['get']['responses']['200']['content'][
        'application/json'
    ]['schema']['$ref'].endswith('/Bilan')
