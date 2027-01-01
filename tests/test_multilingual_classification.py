import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.classifier import FixtureClassifier, RemoteClassifier, SYSTEMS
from app.config import Settings
from app.decisions import Session
from app.main import create_app
from app.protocol import JsonRepository, load_protocols, payload
from app.workflow import Workflow


def catalog():
    protocols = load_protocols()
    return protocols[0], tuple(
        (protocol, JsonRepository(protocol)) for protocol in protocols[1:]
    )


@pytest.mark.parametrize("language", ["ar", "ary"])
def test_each_translated_catalog_matches_all_french_steps(language):
    protocols = load_protocols()
    french = {p.emergency: p for p in protocols if p.language == "fr"}
    translated = {p.emergency: p for p in protocols if p.language == language}

    assert set(translated) == set(french) == {"bleeding", "cardiac_arrest", "choking"}
    for emergency, original in french.items():
        localized = translated[emergency]
        assert localized.id == original.id
        assert localized.version == original.version
        assert localized.source == original.source
        assert localized.approval == "draft_simulation_only"
        assert set(localized.nodes) == set(original.nodes)
        for node_id, node in original.nodes.items():
            translated_node = localized.nodes[node_id]
            assert translated_node.kind == node.kind
            assert translated_node.targets() == node.targets()
            assert translated_node.text
            if node.contact is not None:
                assert translated_node.contact
                assert translated_node.contact != node.contact


@pytest.mark.parametrize(
    "language,description,yes",
    [
        ("ar", "شخص بالغ يختنق", "نعم"),
        ("ary", "واحد راشد كيختنق", "واخا"),
    ],
)
@pytest.mark.parametrize("engine", ["python", "langgraph"])
@pytest.mark.asyncio
async def test_localized_classifier_routes_and_keeps_explicit_confirmation(
    language, description, yes, engine
):
    if engine == "langgraph":
        pytest.importorskip("langgraph.graph")
    primary, extra = catalog()
    workflow = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        engine,
        extra,
        {language: FixtureClassifier(language)},
    )

    session, view = await workflow.run(Session(language=language), "message", description)
    choking = next(p for p, _ in extra if p.language == language and p.emergency == "choking")
    assert session.node == "scene"
    assert view.record == payload(choking, "scene")

    pending_session, pending = await workflow.run(session, "message", yes)
    assert pending.node == "scene"
    assert pending.pending == "yes"
    assert pending_session.pending == "yes"

    confirmed, next_view = await workflow.run(pending_session, "confirm")
    assert confirmed.node == "adult"
    assert next_view.record == payload(choking, "adult")


@pytest.mark.parametrize(
    "language,description,emergency",
    [
        ("ar", "نزيف شديد عند شخص بالغ", "bleeding"),
        ("ar", "شخص بالغ لا يستجيب ولا يتنفس", "cardiac_arrest"),
        ("ar", "شخص بالغ يختنق", "choking"),
        ("ary", "واحد راشد كينزف بزاف", "bleeding"),
        ("ary", "واحد راشد ما كيردش وما كيتنفسش", "cardiac_arrest"),
        ("ary", "واحد راشد كيختنق", "choking"),
    ],
)
@pytest.mark.asyncio
async def test_fixture_routes_all_three_emergencies_in_both_languages(
    language, description, emergency
):
    primary, extra = catalog()
    workflow = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: FixtureClassifier(language)},
    )

    session, view = await workflow.run(Session(language=language), "message", description)
    selected = next(p for p, _ in extra if p.language == language and p.emergency == emergency)

    assert session.node == selected.entry
    assert view.record == payload(selected, selected.entry)


@pytest.mark.parametrize(
    "language,text,expected",
    [
        ("ar", "لا أعرف", "unknown"),
        ("ar", "نعم لا", "changed"),
        ("ar", "طفل يختنق", "unsupported"),
        ("ary", "ما عارفش", "unknown"),
        ("ary", "واخا لا", "changed"),
        ("ary", "طفل كيتخنق", "unsupported"),
    ],
)
def test_localized_safety_overrides_are_conservative(language, text, expected):
    from app.classifier import safety_override

    stage = "intake" if expected == "unsupported" else "answer"
    assert safety_override(text, stage, language) == expected


@pytest.mark.parametrize(
    "language,text",
    [
        ("ar", "وصف غير معروف"),
        ("ary", "شي حالة ما واضحةش"),
    ],
)
@pytest.mark.asyncio
async def test_ambiguous_localized_description_does_not_select_a_protocol(language, text):
    primary, extra = catalog()
    workflow = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: FixtureClassifier(language)},
    )

    session, view = await workflow.run(Session(language=language), "message", text)

    assert session.node == "intake"
    assert view.record is None
    assert view.incident is None


@pytest.mark.parametrize(
    "language,description,no",
    [
        ("ar", "شخص بالغ يختنق", "لا"),
        ("ary", "واحد راشد كيختنق", "ماشي"),
    ],
)
@pytest.mark.asyncio
async def test_localized_uncertain_or_conflicting_answers_stop_guidance(language, description, no):
    primary, extra = catalog()

    class IncorrectlyAffirmative:
        async def classify(self, text, stage, question=""):
            return "choking" if stage == "intake" else "yes"

        async def check(self):
            return True

    workflow = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: IncorrectlyAffirmative()},
    )
    session, _ = await workflow.run(Session(language=language), "message", description)
    for _ in range(4):
        session, _ = await workflow.run(session, "yes")

    session, view = await workflow.run(session, "message", no)
    choking = next(p for p, _ in extra if p.language == language and p.emergency == "choking")
    assert session.node == choking.safety.referral
    assert view.record == payload(choking, choking.safety.referral)


@pytest.mark.parametrize("language", ["ar", "ary"])
@pytest.mark.parametrize("stage", ["intake", "answer"])
@pytest.mark.asyncio
async def test_remote_classifier_uses_the_selected_language_prompt(language, stage):
    settings = Settings(classifier="groq", allow_cloud=True, groq_key="fictional-test-key")

    def handle(request):
        body = json.loads(request.content)
        assert body["messages"][0]["content"] == SYSTEMS[language]
        assert body["messages"][0]["content"] != SYSTEMS["fr"]
        assert body["response_format"]["json_schema"]["strict"] is True
        assert body["response_format"]["json_schema"]["schema"]["properties"]["label"]["enum"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"finish_reason": "stop", "message": {"content": '{"label":"unknown"}'}}
                ]
            },
        )

    classifier = RemoteClassifier(
        settings, httpx.MockTransport(handle), language=language
    )
    assert await classifier.classify("réponse fictive", stage, "question traduite") == "unknown"


@pytest.mark.parametrize("language", ["ar", "ary"])
def test_default_demo_exposes_localized_catalog_without_external_calls(language):
    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/health").json()["languages"] == ["fr", "ar", "ary"]
        created = client.post("/api/sessions", json={"language": language})
        assert created.status_code == 201
        assert created.json()["language"] == language
