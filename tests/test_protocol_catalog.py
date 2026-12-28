import pytest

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

    assert {protocol.emergency for protocol in protocols} == {
        "bleeding",
        "cardiac_arrest",
        "choking",
    }
    assert len(protocols) == 3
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

    assert protocol.nodes["effective_cough"].yes == "cough_support"
    assert protocol.nodes["effective_cough"].no == "back_blows"
    assert protocol.nodes["choking_monitor"].yes == "cleared"
    assert protocol.nodes["choking_monitor"].no == "back_blows"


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
    "emergency,label,expected_node",
    [
        ("cardiac_arrest", "cardiac_arrest", "cpr_start"),
        ("choking", "choking", "cough_support"),
    ],
)
async def test_new_protocols_route_and_retrieve_each_step(emergency, label, expected_node):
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
    for _ in range(4):
        session, view = await workflow.run(session, "yes")

    assert session.node == expected_node
    assert view.record == payload(protocol, expected_node)
