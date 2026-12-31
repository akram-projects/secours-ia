"""Handover to professionals: transitions, blocked guidance and late replies."""

import asyncio

import pytest
from app.classifier import FixtureClassifier
from app.decisions import Session
from app.models import Turn
from app.protocol import JsonRepository, load_protocol
from app.sessions import SessionError, SessionService
from app.workflow import Workflow

pytestmark = pytest.mark.asyncio
ENGINES = ['python', 'langgraph']


def workflow(engine, classifier=None):
    protocol = load_protocol()
    return Workflow(protocol, classifier or FixtureClassifier(), JsonRepository(protocol), engine)


async def play(flow, *actions, session=None):
    session = session or Session()
    for action in actions:
        text = 'Un adulte saigne abondamment du bras' if action == 'message' else ''
        session, view = await flow.run(session, action, text)
    return session, view


@pytest.mark.parametrize('engine', ENGINES)
@pytest.mark.parametrize(
    'actions,relay,options',
    [
        (['pause'], 'call', ('resume', 'operator', 'on_site', 'close')),
        (['pause', 'operator'], 'operator', ('resume', 'on_site', 'close')),
        (['pause', 'operator', 'on_site'], 'on_site', ('resume', 'close')),
        (['pause', 'close'], 'closed', ()),
    ],
)
async def test_guidance_is_blocked_during_relay(engine, actions, relay, options):
    flow = workflow(engine)
    session, view = await play(flow, 'message', 'yes', *actions)
    assert (view.relay, view.options, view.record) == (relay, options, None)
    if relay == 'call':
        assert 'Issue de l’appel inconnue' in view.notice
    with pytest.raises(ValueError):
        await flow.run(session, 'yes')


@pytest.mark.parametrize('engine', ENGINES)
async def test_resume_reassesses_and_keeps_the_report_data(engine):
    flow = workflow(engine)
    _, view = await play(flow, 'message', 'yes', 'no', 'pause', 'operator', 'resume')
    assert (view.node, view.relay, view.paused, view.incident) == ('intake', None, False, 'bleeding')
    assert [(o['node_id'], o['answer']) for o in view.observations] == [
        ('scene', 'yes'),
        ('adult', 'no'),
    ]


async def test_uncertain_answers_are_not_observations():
    _, view = await play(workflow('python'), 'message', 'unknown')
    assert view.observations == ()


@pytest.mark.parametrize('engine', ENGINES)
async def test_relay_survives_a_restart(engine, tmp_path):
    db = tmp_path / 'sessions.db'
    service = SessionService(workflow(engine), db_path=db)
    token = service.create().session_id
    view = await service.turn(
        token, Turn(revision=0, action='message', text='Un adulte saigne abondamment du bras')
    )
    for action in ('yes', 'pause', 'operator'):
        view = await service.turn(token, Turn(revision=view.revision, action=action))
    service.close()

    service = SessionService(workflow(engine), db_path=db)
    assert service.get(token) == view
    view = await service.turn(token, Turn(revision=view.revision, action='on_site'))
    assert view.relay == 'on_site' and view.incident == 'bleeding' and view.observations
    service.close()


class Slow(FixtureClassifier):
    def __init__(self):
        self.started, self.release = asyncio.Event(), asyncio.Event()

    async def classify(self, text, stage, question=''):
        self.started.set()
        await self.release.wait()
        return 'bleeding'


async def test_late_reply_does_not_restart_guidance():
    classifier = Slow()
    service = SessionService(workflow('python', classifier))
    token = service.create().session_id
    late = asyncio.create_task(
        service.turn(token, Turn(revision=0, action='message', text='Au secours'))
    )
    await classifier.started.wait()
    view = await service.turn(token, Turn(revision=0, action='pause'))
    classifier.release.set()
    with pytest.raises(SessionError):
        await late
    assert service.get(token) == view and view.relay == 'call'


@pytest.mark.parametrize('engine', ENGINES)
@pytest.mark.parametrize('action,relay', [('operator', 'operator'), ('on_site', 'on_site'), ('close', 'closed')])
async def test_handover_without_dialing(engine, action, relay):
    flow = workflow(engine)
    for steps in ([], ['message'], ['message', 'yes'], ['message'] + ['yes'] * 5):
        session, view = await play(flow, *steps, action)
        assert session.paused and view.relay == relay
        assert view.record is None and view.pending is None
        assert len(view.observations) == steps.count('yes')
        if action != 'close':
            resumed, _ = await flow.run(session, 'resume')
            assert resumed.node == 'intake' and resumed.observations == session.observations


@pytest.mark.parametrize('action', ['operator', 'on_site'])
async def test_direct_handover_interrupts_a_slow_turn(action):
    classifier = Slow()
    service = SessionService(workflow('python', classifier))
    token = service.create().session_id
    late = asyncio.create_task(
        service.turn(token, Turn(revision=0, action='message', text='Situation fictive'))
    )
    await classifier.started.wait()
    try:
        view = await service.turn(token, Turn(revision=0, action=action))
        assert view.relay == action and view.paused
    finally:
        classifier.release.set()
    with pytest.raises(SessionError, match='stale_revision'):
        await late
    assert service.get(token) == view
