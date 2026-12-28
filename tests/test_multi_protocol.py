# Routing between protocols, using made-up cards that contain no medical advice.

import pytest
from app.classifier import FixtureClassifier
from app.decisions import Session
from app.models import Turn
from app.protocol import JsonRepository, Protocol, load_protocol
from app.sessions import SessionService
from app.workflow import Workflow

pytestmark = pytest.mark.asyncio


def fake(emergency: str) -> Protocol:
    q, i = 'question', 'instruction'
    return Protocol.model_validate(
        {
            'emergency': emergency,
            'id': f'test_{emergency}',
            'version': '0',
            'language': 'fr',
            'approval': 'draft_simulation_only',
            'source': 'test',
            'scope': 'test',
            'entry': 'scene',
            'safety': {'required_checks': ['scene'], 'referral': 'refer',
                       'branches': ['branch'], 'max_clarifications': 1},
            'nodes': {
                'scene': {'kind': q, 'text': 'Q1', 'contact': 'C', 'yes': 'branch', 'no': 'refer',
                          'unknown': 'scene'},
                'branch': {'kind': q, 'text': 'Q2', 'yes': 'a', 'no': 'b', 'unknown': 'refer'},
                'a': {'kind': i, 'text': 'A', 'next': 'refer'},
                'b': {'kind': i, 'text': 'B', 'next': 'refer'},
                'refer': {'kind': 'terminal', 'text': 'R'},
            },
        }
    )


def workflow(engine: str) -> Workflow:
    bleeding = load_protocol()
    extra = tuple((p, JsonRepository(p)) for p in (fake('choking'), fake('cardiac_arrest')))
    return Workflow(bleeding, FixtureClassifier(), JsonRepository(bleeding), engine, extra)


@pytest.mark.parametrize('engine', ['python', 'langgraph'])
@pytest.mark.parametrize(
    'text,protocol_id',
    [
        ('Un adulte saigne abondamment du bras', 'bleeding_adult_simple'),
        ('Un adulte s’étouffe', 'test_choking'),
        ('Un adulte ne respire plus', 'test_cardiac_arrest'),
    ],
)
async def test_routes_to_the_matching_protocol(engine, text, protocol_id):
    session, view = await workflow(engine).run(Session(), 'message', text)
    assert view.record['protocol_id'] == protocol_id
    session, view = await workflow(engine).run(session, 'yes')
    assert view.record['protocol_id'] == protocol_id


@pytest.mark.parametrize('engine', ['python', 'langgraph'])
@pytest.mark.parametrize('answer,node', [('yes', 'a'), ('no', 'b'), ('unknown', 'refer')])
async def test_a_no_answer_can_lead_to_instructions(engine, answer, node):
    flow = workflow(engine)
    session, _ = await flow.run(Session(), 'message', 'Un adulte s’étouffe')
    session, _ = await flow.run(session, 'yes')
    session, view = await flow.run(session, answer)
    assert view.node == node


class Says:
    def __init__(self, label):
        self.label = label

    async def classify(self, text, stage, question=''):
        return self.label

    async def check(self):
        return True


@pytest.mark.parametrize(
    'label,text',
    [
        ('bleeding', 'Il saigne et ne respire plus'),
        ('choking', 'Il s’étouffe et saigne'),
        ('cardiac_arrest', 'Il est inconscient et s’étouffe'),
        ('choking', 'Un enfant s’étouffe'),
    ],
)
async def test_mixed_or_excluded_cases_start_no_protocol(label, text):
    flow = workflow('python')
    flow.classifier = Says(label)
    session, view = await flow.run(Session(), 'message', text)
    assert session.node == 'intake' and view.record is None


@pytest.mark.parametrize('engine', ['python', 'langgraph'])
async def test_active_protocol_survives_a_restart(engine, tmp_path):
    db = tmp_path / 'sessions.db'
    service = SessionService(workflow(engine), db_path=db)
    token = service.create().session_id
    view = await service.turn(token, Turn(action='message', text='Un adulte s’étouffe', revision=0))
    view = await service.turn(token, Turn(action='yes', revision=view.revision))
    service.close()

    service = SessionService(workflow(engine), db_path=db)
    assert service.get(token) == view
    view = await service.turn(token, Turn(action='no', revision=view.revision))
    assert view.node == 'b' and view.record['protocol_id'] == 'test_choking'
    service.close()