import pytest

from app.classifier import FixtureClassifier
from app.decisions import Session
from app.protocol import (
    JsonRepository,
    Protocol,
    load_protocol,
    load_protocols,
    payload,
    point_id,
)
from app.workflow import Workflow


def test_three_protocol_catalog_is_valid_and_unique():
    protocols = load_protocols()
    french = [p for p in protocols if p.language == 'fr']

    assert {protocol.emergency for protocol in french} == {
        "bleeding",
        "cardiac_arrest",
        "choking",
    }
    assert len(french) == 3
    assert len(
        {
            point_id(protocol, node_id)
            for protocol in protocols
            for node_id in protocol.nodes
        }
    ) == sum(len(protocol.nodes) for protocol in protocols)


@pytest.mark.parametrize(
    "emergency,protocol_id",
    [
        ("cardiac_arrest", "cardiac_arrest_adult_simple"),
        ("choking", "choking_adult_simple"),
    ],
)
def test_new_protocol_has_expected_branches(emergency, protocol_id):
    protocol = next(
        protocol for protocol in load_protocols() if protocol.emergency == emergency
    )

    assert protocol.id == protocol_id
    assert protocol.approval == "draft_simulation_only"
    assert protocol.language == "fr"
    assert protocol.nodes[protocol.safety.referral].kind == "terminal"
    assert Protocol.model_validate(protocol.model_dump()).id == protocol_id


def test_cardiac_arrest_branch_requires_breathing_check():
    protocols = load_protocols()
    protocol = next(p for p in protocols if p.emergency == "cardiac_arrest")

    assert protocol.nodes["breathing"].yes == "cpr_start"
    assert protocol.nodes["breathing"].no == "refer"
    assert protocol.nodes["cpr_start"].next == "cpr_monitor"
    assert protocol.nodes["cpr_monitor"].yes == "recovery"
    assert protocol.nodes["cpr_monitor"].no == "cpr_continue"


def test_choking_branch_distinguishes_effective_cough():
    protocols = load_protocols()
    protocol = next(p for p in protocols if p.emergency == "choking")

    assert protocol.nodes["conscious"].no == "refer"
    assert protocol.nodes["conscious"].unknown == "refer"
    assert protocol.nodes["effective_cough"].yes == "cough_support"
    assert protocol.nodes["effective_cough"].no == "back_blows"
    assert protocol.nodes["choking_monitor"].yes == "cleared"
    assert protocol.nodes["choking_monitor"].no == "effective_cough"


@pytest.mark.asyncio
@pytest.mark.parametrize("engine", ["python", "langgraph"])
@pytest.mark.parametrize("first_answer", ["yes", "no"])
@pytest.mark.parametrize(
    "answers,expected",
    [
        (["no"], "refer"),
        (["unknown"], "refer"),
        (["yes", "unknown"], "refer"),
        (["yes", "yes"], "cleared"),
        (["yes", "no", "yes"], "cough_support"),
        (["yes", "no", "no"], "back_blows"),
        (["yes", "no", "unknown", "unknown"], "refer"),
    ],
)
async def test_choking_reassessment(engine, first_answer, answers, expected):
    protocol = next(p for p in load_protocols() if p.emergency == "choking")
    flow = Workflow(protocol, FixtureClassifier(), JsonRepository(protocol), engine)
    session, _ = await flow.run(Session(), "message", "Un adulte s’étouffe")
    for step in ("scene", "adult", "choking", "conscious"):
        assert session.node == step
        session, _ = await flow.run(session, "yes")
    assert session.node == "effective_cough"
    session, _ = await flow.run(session, first_answer)
    session, _ = await flow.run(session, "next")
    assert session.node == "monitor_conscious"
    for answer in answers:
        assert protocol.nodes[session.node].kind == "question"
        session, view = await flow.run(session, answer)
    assert session.node == expected
    assert view.record == payload(protocol, expected)


@pytest.mark.asyncio
async def test_every_new_card_matches_json_repository():
    for protocol in load_protocols():
        repository = JsonRepository(protocol)
        assert await repository.check()
        for node_id in protocol.nodes:
            record = await repository.get(node_id)
            assert record["protocol_id"] == protocol.id
            assert record["node_id"] == node_id


def test_existing_bleeding_protocol_still_loads():
    protocol = load_protocol()

    assert protocol.emergency == "bleeding"
    assert protocol.id == "bleeding_adult_simple"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "emergency,label,checks,expected_node",
    [
        ("cardiac_arrest", "cardiac_arrest", 4, "cpr_start"),
        ("choking", "choking", 5, "cough_support"),
    ],
)
async def test_new_protocols_route_and_retrieve_each_step(emergency, label, checks, expected_node):
    protocols = load_protocols()
    primary, *extra = protocols

    class Classifier:
        async def classify(self, text, stage, question=""):
            return label

        async def check(self):
            return True

    workflow = Workflow(
        primary,
        Classifier(),
        JsonRepository(primary),
        "python",
        tuple((protocol, JsonRepository(protocol)) for protocol in extra),
    )

    session, view = await workflow.run(Session(), "message", "scénario fictif")
    assert view.record == payload(next(p for p in protocols if p.emergency == emergency), "scene")

    protocol = next(p for p in protocols if p.emergency == emergency)
    for _ in range(checks):
        session, view = await workflow.run(session, "yes")

    assert session.node == expected_node
    assert view.record == payload(protocol, expected_node)


@pytest.mark.asyncio
@pytest.mark.parametrize('engine', ['python', 'langgraph'])
@pytest.mark.parametrize('description,steps,answer', [
    ('Un adulte ne respire plus', 2, 'Oui, il ne répond pas.'),
    ('Un adulte ne respire plus', 3, 'Oui, elle ne respire pas'),
    ('Un adulte s’étouffe', 2, 'Oui, il s’étouffe !'),
])
async def test_restatement_requires_confirmation_only_at_the_right_question(engine, description, steps, answer):
    primary, *others = load_protocols()
    flow = Workflow(primary, FixtureClassifier(), JsonRepository(primary), engine,
                    tuple((p, JsonRepository(p)) for p in others))
    scene, _ = await flow.run(Session(), 'message', description)
    _, unexpected = await flow.run(scene, 'message', answer)
    assert unexpected.node == 'refer' and unexpected.pending is None
    state = scene
    for _ in range(steps):
        state, _ = await flow.run(state, 'yes')
    pending, question = await flow.run(state, 'message', answer)
    assert question.node == state.node and question.pending == 'yes'
    assert question.observations == state.observations
    _, confirmed = await flow.run(pending, 'confirm')
    assert len(confirmed.observations) == steps + 1
    for extra in [' mais son état a changé', ' et il saigne', ' non', ' ?']:
        _, interrupted = await flow.run(state, 'message', answer + extra)
        assert interrupted.node == 'refer' and interrupted.pending is None
        assert interrupted.observations == state.observations
