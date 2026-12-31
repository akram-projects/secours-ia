"""Regression checks for the adult bleeding simulation. No external API calls."""

import asyncio
import json

import httpx
import pytest
from app.classifier import FixtureClassifier, RemoteClassifier, parse
from app.config import Settings
from app.main import create_app
from app.protocol import JsonRepository, load_protocol, payload
from app.workflow import Session, Workflow
from fastapi.testclient import TestClient

DESCRIPTION = 'Un adulte saigne abondamment du bras'
STEPS = ('scene', 'adult', 'breathing', 'wound', 'object', 'pressure', 'maintain', 'monitor')


@pytest.fixture
def client():
    with TestClient(create_app(Settings())) as c:
        yield c


def turn(c, session, action, text='', status=200):
    token = session['session_id']
    response = c.post(
        f'/api/sessions/{token}/turn',
        json={'revision': session['revision'], 'action': action, 'text': text},
    )
    assert response.status_code == status, response.text
    return dict(session_id=token, **response.json())


def at_step(c, step):
    session = c.post('/api/sessions').json()
    session = turn(c, session, 'message', DESCRIPTION)
    for expected in STEPS:
        assert session['node'] == expected
        if step == expected:
            return session
        action = 'yes' if session['record']['kind'] == 'question' else 'next'
        session = turn(c, session, action)
    raise ValueError(step)


def assert_referred(c, session):
    assert session['record'] == payload(load_protocol(), 'refer')
    assert set(session['options']) == {'pause', 'change', 'operator', 'on_site', 'close'}
    assert session['pending'] is None
    for blocked in ('yes', 'confirm', 'next'):
        turn(c, session, blocked, status=409)


@pytest.mark.parametrize('step', STEPS)
def test_new_symptom_stops_guidance_at_every_step(client, step):
    session = at_step(client, step)
    assert 'message' in session['options']
    session = turn(client, session, 'message', 'Il ne respire plus')
    assert_referred(client, session)


@pytest.mark.parametrize('step', STEPS)
def test_change_forgets_previous_checks_and_invalidates_old_buttons(client, step):
    old = at_step(client, step)
    assert 'change' in old['options']
    session = turn(client, old, 'change')
    assert session['node'] == 'intake' and not session['paused']
    assert session['pending'] is session['record'] is None
    assert 'Contactez les secours' in session['notice']
    turn(client, old, 'yes' if 'yes' in old['options'] else 'next', status=409)
    for blocked in ('yes', 'next', 'confirm'):
        turn(client, session, blocked, status=409)
    first = turn(client, session, 'message', DESCRIPTION)
    assert first['node'] == 'scene' and 'Simulez l’appel aux secours' in first['record']['contact']


@pytest.mark.parametrize('action', ['change', 'pause', 'message'])
def test_pending_confirmation_is_cancelled(client, action):
    session = turn(client, at_step(client, 'object'), 'message', 'Oui')
    assert session['record']['node_id'] == 'object' and session['pending'] == 'yes'
    text = 'Son état a changé' if action == 'message' else ''
    stopped = turn(client, session, action, text)
    assert stopped['pending'] is None
    assert stopped['record'] is None or stopped['record']['kind'] == 'terminal'
    turn(client, stopped, 'confirm', status=409)
    if action == 'pause':
        turn(client, stopped, 'change', status=409)
        assert turn(client, stopped, 'resume')['node'] == 'intake'


@pytest.mark.parametrize('step', STEPS[:5])
def test_clarification_budget_shared_by_text_and_buttons(client, step):
    first = turn(client, at_step(client, step), 'message', 'Oui et non')
    assert first['node'] == step and not first['pending']
    assert_referred(client, turn(client, first, 'unknown'))


def test_corrections_cannot_reset_budget(client):
    session = turn(client, at_step(client, 'object'), 'unknown')
    pending = turn(client, session, 'message', 'oui')
    assert_referred(client, turn(client, pending, 'reject'))


def test_budget_is_per_question_and_resets_after_reassessment(client):
    s = turn(client, at_step(client, 'scene'), 'unknown')
    s = turn(client, s, 'yes')
    s = turn(client, s, 'message', 'Je ne sais pas')
    assert s['node'] == 'adult'
    s = turn(client, s, 'change')
    s = turn(client, s, 'message', DESCRIPTION)
    assert turn(client, s, 'unknown')['node'] == 'scene'


def test_monitor_uncertainty_still_refers_immediately(client):
    assert_referred(client, turn(client, at_step(client, 'monitor'), 'unknown'))


def test_repeated_uncertainty_at_intake(client):
    s = client.post('/api/sessions').json()
    first = turn(client, s, 'message', 'Au secours')
    assert first['node'] == 'intake' and 'Contactez les secours' in first['notice']
    assert_referred(client, turn(client, first, 'message', 'Je ne sais pas'))


def test_class_changes_are_out_of_context_at_intake():
    with pytest.raises(ValueError):
        parse('{"label":"changed"}', 'intake')


@pytest.mark.parametrize(
    'text,label,remote_answer',
    [
        ('Oui, mais il ne respire plus !', 'yes', False),
        ('NON, il est inconscient', 'no', False),
        ('Il ne répond plus', 'unknown', False),
        ('Je me suis trompé, la personne est un enfant', 'yes', False),
        ('Oui puis non', 'yes', False),
        ('Non', 'yes', True),
        ('Oui', 'no', True),
        ('Un autre événement vient de se produire', 'changed', True),
        ('Un autre événement vient de se produire', 'unknown', True),
    ],
)
def test_free_text_cannot_approve_previous_assessment(text, label, remote_answer):
    settings = Settings(classifier='groq', groq_key='test', allow_cloud=True)
    stages = []

    def respond(request):
        stage = json.loads(json.loads(request.content)['messages'][1]['content'])['stage']
        stages.append(stage)
        content = json.dumps({'label': 'bleeding' if stage == 'intake' else label})
        return httpx.Response(
            200,
            json={
                'choices': [
                    {'finish_reason': 'stop', 'message': {'content': content}},
                ]
            },
        )

    classifier = RemoteClassifier(settings, httpx.MockTransport(respond))
    with TestClient(create_app(settings, classifier=classifier)) as c:
        assert_referred(c, turn(c, at_step(c, 'object'), 'message', text))
    assert stages == (['intake', 'answer'] if remote_answer else ['intake'])


def test_mixed_emergency_blocks_positive_intake_even_with_bad_model():
    with TestClient(create_app(Settings(), classifier=FailingAnswer())) as c:
        s = c.post('/api/sessions').json()
        s = turn(c, s, 'message', 'Il saigne beaucoup et ne respire plus')
        assert s['node'] == 'intake' and s['record'] is None
        assert s['notice'].startswith('Contactez les secours')


class FailingAnswer(FixtureClassifier):
    async def classify(self, text, stage, question=''):
        if stage == 'intake':
            return 'bleeding'
        raise TimeoutError()


def test_classifier_failure_cannot_leave_yes_enabled():
    with TestClient(create_app(Settings(), classifier=FailingAnswer())) as c:
        s = turn(c, at_step(c, 'object'), 'message', 'Message non analysé')
        assert s['error'] and s['node'] == 'intake' and s['record'] is None
        turn(c, s, 'yes', status=409)


@pytest.mark.asyncio
@pytest.mark.parametrize('engine', ['python', 'langgraph'])
async def test_change_wins_during_delayed_instruction_lookup(engine):
    if engine == 'langgraph':
        pytest.importorskip('langgraph.graph')
    started, release = asyncio.Event(), asyncio.Event()

    class DelayedInstruction(JsonRepository):
        async def get(self, node_id):
            if node_id == 'pressure':
                started.set()
                await release.wait()
            return await super().get(node_id)

    app = create_app(Settings(graph=engine), repository=DelayedInstruction(load_protocol()))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url='http://test'
    ) as c:
        session = (await c.post('/api/sessions')).json()
        path = f'/api/sessions/{session["session_id"]}'

        async def send(revision, action, text=''):
            return await c.post(
                path + '/turn', json={'revision': revision, 'action': action, 'text': text}
            )

        await send(0, 'message', DESCRIPTION)
        for revision in range(1, 5):
            assert (await send(revision, 'yes')).status_code == 200
        delayed = asyncio.create_task(send(5, 'yes'))
        try:
            await asyncio.wait_for(started.wait(), 3)
            stopped = await asyncio.wait_for(send(5, 'change'), 3)
            assert stopped.json()['node'] == 'intake'
        finally:
            release.set()
        assert (await delayed).status_code == 409
        assert (await c.get(path)).json() == stopped.json()


@pytest.mark.asyncio
async def test_direct_workflow_cannot_skip_questions_while_paused():
    protocol = load_protocol()
    workflow = Workflow(protocol, FixtureClassifier(), JsonRepository(protocol), 'python')
    with pytest.raises(ValueError):
        await workflow.run(Session(paused=True), 'change')
