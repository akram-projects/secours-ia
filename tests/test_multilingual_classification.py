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
        ("ar", "شخص بالغ لا يستجيب ولا يتنفس بشكل طبيعي", "cardiac_arrest"),
        ("ar", "شخص بالغ يختنق", "choking"),
        ("ary", "واحد راشد كينزف بزاف", "bleeding"),
        ("ary", "واحد راشد ما كيردش وما كيتنفسش", "cardiac_arrest"),
        ("ary", "واحد راشد ما كيردش وما كيتنفسش عادي", "cardiac_arrest"),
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


@pytest.mark.parametrize(
    "language,text,forced_label",
    [
        ("ar", "الشخص البالغ لا ينزف", "bleeding"),
        ("ar", "شخص بالغ لا يعاني من نزيف", "bleeding"),
        ("ar", "الشخص البالغ لا ينزف", "choking"),
        ("ar", "شخص بالغ لا يختنق", "bleeding"),
        ("ar", "بالغ بدون نزيف", "bleeding"),
        ("ar", "شخص بالغ توقف النزيف لديه", "bleeding"),
        ("ar", "شخص بالغ كان ينزف لكن الآن لا ينزف", "bleeding"),
        ("ary", "هاد الراشد ما كينزفش", "bleeding"),
        ("ary", "هاد الراشد ما فيهش نزيف", "bleeding"),
        ("ary", "هاد الراشد ما كينزفش", "choking"),
        ("ary", "هاد الراشد ماكينزفش", "bleeding"),
        ("ary", "راشد ما بقاش كينزف", "bleeding"),
        ("ary", "راشد وقف الدم ديالو", "bleeding"),
        ("ar", "الطفل ينزف", "bleeding"),
        ("ar", "طفل ينزف", "bleeding"),
        ("ar", "الرضيع يختنق", "choking"),
        ("ary", "دري كينزف بزاف", "bleeding"),
        ("ar", "شخص بالغ ينزف ويختنق", "bleeding"),
        ("ar", "شخص بالغ ينزف ويختنق", "choking"),
        ("ar", "شخص بالغ ينزف وفي الجرح جسم مغروس", "bleeding"),
        ("ary", "راشد كينزف وعندو حاجة مغروسة فالجرح", "bleeding"),
        ("ar", "شخص بالغ لا يختنق", "choking"),
        ("ary", "هاد الراشد ما كيختنقش", "choking"),
        ("ar", "شخص بالغ واعٍ ويتنفس بشكل طبيعي", "cardiac_arrest"),
        ("ar", "شخص بالغ يتنفس بشكل طبيعي", "cardiac_arrest"),
        ("ar", "شخص بالغ لا يستجيب ويتنفس بشكل طبيعي", "cardiac_arrest"),
        ("ary", "واحد راشد كيتنفس عادي", "cardiac_arrest"),
    ],
)
@pytest.mark.asyncio
async def test_localized_intake_blocks_contradictory_or_unsupported_forced_labels(
    language, text, forced_label
):
    primary, extra = catalog()

    class WrongClassifier:
        async def classify(self, msg, stage, question=""):
            return forced_label

        async def check(self):
            return True

    workflow = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: WrongClassifier()},
    )
    session, view = await workflow.run(Session(language=language), "message", text)

    assert session.node == "intake"
    assert view.record is None
    assert view.incident is None


@pytest.mark.parametrize(
    "language,text,expected_label",
    [
        ("ar", "شخص بالغ لا يستجيب ولا يتنفس", "cardiac_arrest"),
        ("ar", "شخص بالغ لا يستجيب ولا يتنفس بشكل طبيعي", "cardiac_arrest"),
        ("ar", "الشخص البالغ لا يستجيب بشكل طبيعي ولا يتنفس", "cardiac_arrest"),
        ("ar", "شخص بالغ لا يعاني من نزيف ولا يستجيب ولا يتنفس", "cardiac_arrest"),
        ("ar", "الشخص البالغ لا ينزف، لا يستجيب ولا يتنفس", "cardiac_arrest"),
        ("ary", "واحد راشد ما كيردش وما كيتنفسش", "cardiac_arrest"),
        ("ary", "هاد الراشد ما كينزفش، ما كيردش وما كيتنفسش", "cardiac_arrest"),
    ],
)
@pytest.mark.asyncio
async def test_localized_cardiac_negations_are_not_rejected_and_ruled_out_bleeding_is_not_inferred(
    language, text, expected_label
):
    primary, extra = catalog()

    class CardiacDouble:
        async def classify(self, msg, stage, question=""):
            return expected_label

        async def check(self):
            return True

    workflow = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: CardiacDouble()},
    )
    session, view = await workflow.run(Session(language=language), "message", text)

    assert session.node == "scene"
    assert view.incident == expected_label
    assert view.record is not None
    assert view.record["language"] == language


@pytest.mark.parametrize(
    "language,description,answer,forced_answer",
    [
        ("ar", "نزيف شديد عند شخص بالغ", "لا، المكان غير آمن", "yes"),
        ("ar", "نزيف شديد عند شخص بالغ", "المكان غير آمن", "yes"),
        ("ar", "نزيف شديد عند شخص بالغ", "نعم، المكان غير آمن", "yes"),
        ("ar", "نزيف شديد عند شخص بالغ", "المكان ليس آمناً", "yes"),
        ("ar", "نزيف شديد عند شخص بالغ", "لَا، اَلْمَكَانُ غَيْرُ آمِنٍ", "yes"),
        ("ar", "نزيف شديد عند شخص بالغ", "كلا، ليس كذلك", "yes"),
        ("ar", "نزيف شديد عند شخص بالغ", "نعم، المكان آمن", "no"),
        ("ar", "نزيف شديد عند شخص بالغ", "نعم، لكن المكان غير آمن", "yes"),
        ("ar", "نزيف شديد عند شخص بالغ", "نعم، عفوا، لا", "yes"),
        ("ary", "واحد راشد كينزف بزاف", "لا البلاصة ماشي آمنة", "yes"),
        ("ary", "واحد راشد كينزف بزاف", "البلاصة ماشي آمنة", "yes"),
        ("ary", "واحد راشد كينزف بزاف", "واخا، البلاصة ماشي آمنة", "yes"),
        ("ary", "واحد راشد كينزف بزاف", "ماشي آمنة", "yes"),
        ("ary", "واحد راشد كينزف بزاف", "واخا، البلاصة آمنة", "no"),
        ("ary", "واحد راشد كينزف بزاف", "واخا، ولكن البلاصة ماشي آمنة", "yes"),
    ],
)
@pytest.mark.asyncio
async def test_localized_scene_answer_contradictions_never_pend_or_record(
    language, description, answer, forced_answer
):
    primary, extra = catalog()

    class ForcedAnswer:
        async def classify(self, msg, stage, question=""):
            return forced_answer

        async def check(self):
            return True

    fixture_wf = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: FixtureClassifier(language)},
    )
    scene_session, _ = await fixture_wf.run(Session(language=language), "message", description)
    assert scene_session.node == "scene"

    wrong_wf = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: ForcedAnswer()},
    )
    result, view = await wrong_wf.run(scene_session, "message", answer)
    bleeding = next(p for p, _ in extra if p.language == language and p.emergency == "bleeding")

    assert result.node == bleeding.safety.referral
    assert result.pending is None
    assert view.pending is None
    assert result.observations == ()
    assert view.record == payload(bleeding, bleeding.safety.referral)


@pytest.mark.parametrize(
    "language,text",
    [
        ("ar", "لا أعرف"),
        ("ar", "لَا أَعْرِفُ"),
        ("ar", "لا أدري"),
        ("ar", "لا أعرف، ربما"),
        ("ar", "نعم، لست متأكدا"),
        ("ary", "ما عارفش"),
        ("ary", "ماعارفش"),
        ("ary", "مَا عَارْفْشْ"),
        ("ary", "ماعرفتش"),
        ("ary", "ماشي متأكد"),
        ("ary", "واخا، ما عارفش"),
    ],
)
@pytest.mark.asyncio
async def test_localized_uncertainty_keeps_unknown_precedence_over_leading_negative(
    language, text
):
    from app.classifier import safety_override

    assert safety_override(text, "answer", language) == "unknown"
    primary, extra = catalog()
    description = "نزيف شديد عند شخص بالغ" if language == "ar" else "واحد راشد كينزف بزاف"

    class ForcedYes:
        async def classify(self, msg, stage, question=""):
            return "yes"

        async def check(self):
            return True

    fixture_wf = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: FixtureClassifier(language)},
    )
    scene, _ = await fixture_wf.run(Session(language=language), "message", description)
    wf = Workflow(
        primary,
        FixtureClassifier(),
        JsonRepository(primary),
        "python",
        extra,
        {language: ForcedYes()},
    )
    clarified, view = await wf.run(scene, "message", text)

    assert clarified.node == "scene"
    assert clarified.pending is None
    assert clarified.clarifications == 1
    assert view.observations == ()


@pytest.mark.parametrize("engine", ["python", "langgraph"])
@pytest.mark.parametrize(
    "language,node,text",
    [
        ("ar", "response", "لا يستجيب"),
        ("ar", "breathing", "لا يتنفس"),
        ("ar", "breathing", "لَا يَتَنَفَّسُ بشكل طبيعي."),
        ("ary", "response", "ما كيردش"),
        ("ary", "response", "ماكيردش"),
        ("ary", "breathing", "ما كيتنفسش"),
        ("ary", "breathing", "ماكيتنفسش عادي"),
    ],
)
@pytest.mark.asyncio
async def test_cardiac_restatement_requires_matching_question_and_confirmation(
    engine, language, node, text
):
    if engine == "langgraph":
        pytest.importorskip("langgraph.graph")
    primary, extra = catalog()
    workflow = Workflow(
        primary, FixtureClassifier(), JsonRepository(primary), engine, extra,
        {language: FixtureClassifier(language)},
    )
    session = Session(language=language, emergency="cardiac_arrest", node=node)
    pending, view = await workflow.run(session, "message", text)
    assert view.node == node and view.pending == "yes"
    assert not pending.observations
    confirmed, _ = await workflow.run(pending, "confirm")
    assert confirmed.observations[-1]["answer"] == "yes"
    assert confirmed.observations[-1]["question"] == view.record["text"]

    other = Session(language=language, emergency="bleeding", node="breathing")
    for state, reply in [
        (other, text),
        (session, text + "؟"),
        (session, text + " ولكن تغيرت الحالة"),
    ]:
        interrupted, view = await workflow.run(state, "message", reply)
        assert view.node == "refer" and view.pending is None
        assert not interrupted.observations


def test_word_boundaries_and_negative_question_verb_negation():
    from app.classifier import conflicts_with_answer, norm, normalize_answer, safety_override

    assert FixtureClassifier.normalize_choice("كيرد", "cardiac_arrest", "response", "ary") == "لا"
    assert FixtureClassifier.normalize_choice("لا، يستجيب", "cardiac_arrest", "response", "ar") == "لا، يستجيب"
    assert norm("الـطـفـل") == "الطفل"
    assert safety_override("متطفل يضحك", "intake", "ar") is None
    assert safety_override("لا ادري", "intake", "ary") is None
    assert conflicts_with_answer("لا يستجيب", "yes", "ar") is False
    for reply in ("لا، يستجيب", "لا، يتنفس", "لا يستجيب؟", "لا يتنفس؟"):
        for node in ("response", "breathing"):
            assert normalize_answer(reply, "cardiac_arrest", node, "ar") == reply
    assert conflicts_with_answer("لا، المكان غير آمن", "yes", "ar") is True
    assert conflicts_with_answer("لا البلاصة ماشي آمنة", "yes", "ary") is True
    assert conflicts_with_answer("نعم، المكان آمن", "no", "ar") is True
    assert conflicts_with_answer("واخا، البلاصة آمنة", "no", "ary") is True


@pytest.mark.asyncio
async def test_remote_provider_path_uses_same_workflow_safeguards():
    settings = Settings(classifier="groq", allow_cloud=True, groq_key="fictional-test-key")
    calls = []

    def handle(request):
        body = json.loads(request.content)
        payload_data = json.loads(body["messages"][1]["content"])
        calls.append(payload_data["stage"])
        forced = "bleeding" if payload_data["stage"] == "intake" else "yes"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps({"label": forced})},
                    }
                ]
            },
        )

    primary, extra = catalog()
    remote_ar = RemoteClassifier(settings, httpx.MockTransport(handle), language="ar")
    wf = Workflow(primary, FixtureClassifier(), JsonRepository(primary), "python", extra, {"ar": remote_ar})

    blocked_intake, intake_view = await wf.run(
        Session(language="ar"), "message", "الشخص البالغ لا ينزف"
    )
    assert blocked_intake.node == "intake"
    assert intake_view.record is None
    assert intake_view.incident is None

    fixture_wf = Workflow(
        primary, FixtureClassifier(), JsonRepository(primary), "python", extra, {"ar": FixtureClassifier("ar")}
    )
    scene, _ = await fixture_wf.run(Session(language="ar"), "message", "نزيف شديد عند شخص بالغ")
    blocked_answer, answer_view = await wf.run(scene, "message", "لا، المكان غير آمن")
    bleeding = next(p for p, _ in extra if p.language == "ar" and p.emergency == "bleeding")
    assert blocked_answer.node == bleeding.safety.referral
    assert blocked_answer.pending is None
    assert blocked_answer.observations == ()
    assert answer_view.record == payload(bleeding, bleeding.safety.referral)
    assert calls == ["intake", "answer"]


@pytest.mark.parametrize(
    "language,emergency,description,affirmative",
    [
        ("fr", "bleeding", "Un adulte saigne abondamment du bras", "oui"),
        ("fr", "cardiac_arrest", "Un adulte ne respire plus", "oui"),
        ("fr", "choking", "Un adulte s’étouffe", "oui"),
        ("ar", "bleeding", "نزيف شديد عند شخص بالغ", "نعم"),
        ("ar", "cardiac_arrest", "شخص بالغ لا يستجيب ولا يتنفس", "نعم"),
        ("ar", "choking", "شخص بالغ يختنق", "نعم"),
        ("ary", "bleeding", "واحد راشد كينزف بزاف", "واخا"),
        ("ary", "cardiac_arrest", "واحد راشد ما كيردش وما كيتنفسش", "واخا"),
        ("ary", "choking", "واحد راشد كيختنق", "واخا"),
    ],
)
def test_full_nine_matrix_reload_confirmation_and_report_language(
    language, emergency, description, affirmative, tmp_path
):
    settings = Settings(session_db_path=str(tmp_path / f"{language}-{emergency}.db"))
    with TestClient(create_app(settings)) as client:
        created = client.post("/api/sessions", json={"language": language}).json()
        path = f"/api/sessions/{created['session_id']}"
        scene = client.post(
            f"{path}/turn", json={"revision": 0, "action": "message", "text": description}
        ).json()
        assert scene["node"] == "scene"
        assert scene["incident"] == emergency
        assert scene["record"]["language"] == language
        scene_question = scene["record"]["text"]

        pending = client.post(
            f"{path}/turn", json={"revision": 1, "action": "message", "text": affirmative}
        ).json()
        assert pending["node"] == "scene"
        assert pending["pending"] == "yes"

    # Reload against the same SQLite database.
    with TestClient(create_app(settings)) as client:
        reloaded = client.get(path).json()
        assert reloaded["pending"] == "yes"
        assert reloaded["language"] == language

        adult = client.post(
            f"{path}/turn", json={"revision": 2, "action": "confirm"}
        ).json()
        assert adult["node"] == "adult"
        assert adult["record"]["language"] == language

        bilan = client.get(f"{path}/bilan").json()
        assert bilan["language"] == language
        assert bilan["incident"]["type"] == emergency
        assert bilan["incident"]["language"] == language
        assert bilan["confirmed_observations"][0]["language"] == language
        assert bilan["confirmed_observations"][0]["question"] == scene_question
        assert bilan["confirmed_observations"][0]["answer"] == "yes"


@pytest.mark.asyncio
@pytest.mark.parametrize("engine", ["python", "langgraph"])
@pytest.mark.parametrize(
    "language,emergency,node,positive,negative",
    [
        ("fr", "bleeding", "object", "Aucun objet fiché dans la plaie", "Un objet est fiché dans la plaie"),
        ("fr", "cardiac_arrest", "response", "Elle ne réagit pas", "Elle réagit"),
        ("fr", "cardiac_arrest", "breathing", "Respiration absente ou anormale", "Elle respire normalement"),
        ("ar", "bleeding", "object", "لا يوجد جسم مغروس في الجرح", "يوجد جسم مغروس في الجرح"),
        ("ar", "cardiac_arrest", "response", "لا يستجيب", "يستجيب"),
        ("ar", "cardiac_arrest", "breathing", "لا يتنفس أو تنفسه غير طبيعي", "يتنفس بشكل طبيعي"),
        ("ary", "bleeding", "object", "ما كاين حتى شي حاجة مغروسة فالجرح", "كاينة شي حاجة مغروسة فالجرح"),
        ("ary", "cardiac_arrest", "response", "ما كيردش", "كيردّ"),
        ("ary", "cardiac_arrest", "breathing", "ما كيتنفسش ولا النفس ديالو ماشي عادي", "كيتنفس عادي"),
    ],
)
async def test_fixture_choice_requires_exact_question_and_confirmation(
    engine, language, emergency, node, positive, negative
):
    if engine == "langgraph":
        pytest.importorskip("langgraph.graph")
    primary, extra = catalog()
    workflow = Workflow(
        primary, FixtureClassifier(), JsonRepository(primary), engine, extra,
        {language: FixtureClassifier(language)},
    )
    current = Session(language=language, emergency=emergency, node=node)
    other = Session(language=language, emergency="bleeding", node="breathing")
    for phrase, action in [(positive, "yes"), (negative, "no")]:
        pending, view = await workflow.run(current, "message", phrase + ".")
        assert view.node == node and view.pending == action and not view.observations
        confirmed, _ = await workflow.run(pending, "confirm")
        direct, _ = await workflow.run(current, action)
        assert confirmed.node == direct.node
        assert confirmed.observations == direct.observations
        rejected, _ = await workflow.run(pending, "reject")
        assert not rejected.observations and not rejected.pending
        for state, text in [(other, phrase), (current, phrase + "?"), (current, phrase + " + autre symptôme")]:
            interrupted, view = await workflow.run(state, "message", text)
            assert view.node == "refer" and not interrupted.pending and not interrupted.observations


@pytest.mark.asyncio
async def test_other_classifiers_keep_original_text_for_contextual_choice():
    received = []

    class OtherClassifier:
        async def classify(self, text, stage, question=""):
            received.append(text)
            return "unknown"

    primary, extra = catalog()
    workflow = Workflow(primary, OtherClassifier(), JsonRepository(primary), "python", extra)
    current = Session(emergency="cardiac_arrest", node="response")
    _, view = await workflow.run(current, "message", "Elle ne réagit pas")
    assert received == ["Elle ne réagit pas"]
    assert view.node == "refer" and not view.pending
