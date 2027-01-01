"""Synthetic variants only. No translated first-aid content or external provider."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main
import app.protocol as protocol_module
from app.classifier import FixtureClassifier
from app.config import Settings
from app.decisions import Session
from app.main import create_app
from app.protocol import (
    JsonRepository,
    Protocol,
    QdrantRepository,
    index_protocols,
    load_protocols,
    payload,
    point_id,
)
from app.workflow import Workflow


def variant(original, language):
    data = original.model_dump()
    data['language'] = language
    for key, node in data['nodes'].items():
        node['text'] = f'{language} {original.emergency} {key}'
        if node['contact']:
            node['contact'] = f'{language} contact'
    return Protocol.model_validate(data)


class SyntheticClassifier:
    def __init__(self, language):
        self.language = language

    async def classify(self, text, stage, question=''):
        if stage == 'intake':
            return 'choking' if text == self.language else 'unsupported'
        return 'yes' if question.startswith(self.language + ' ') else 'unknown'

    async def check(self):
        return True


def french_catalog():
    return tuple(p for p in load_protocols() if p.language == 'fr')


def test_load_protocols_keeps_all_variants_for_ingestion(tmp_path, monkeypatch):
    fr = french_catalog()
    books = fr + tuple(variant(p, lang) for p in fr for lang in ('ar', 'ary'))
    data = tmp_path / 'data'
    data.mkdir()
    for p in books:
        path = data / f'{p.language}_{p.emergency}.json'
        path.write_text(p.model_dump_json(), encoding='utf-8')
    monkeypatch.setattr(protocol_module, 'ROOT', tmp_path)
    loaded = load_protocols()
    assert all(p.language == 'fr' for p in loaded[:len(fr)])
    assert len(loaded) == len(books)
    assert index_protocols(loaded) == index_protocols(books)
    ids = [point_id(p, key) for p in loaded for key in p.nodes]
    assert len(set(ids)) == len(ids)


@pytest.mark.parametrize('language', ['ar', 'ary'])
def test_variant_must_keep_the_reference_graph_and_source(language):
    original = next(p for p in french_catalog() if p.emergency == 'choking')
    translated = variant(original, language)
    assert point_id(translated, 'scene') != point_id(original, 'scene')
    assert index_protocols((translated, original))[language]['choking'] == translated
    for field in ('version', 'id', 'source'):
        with pytest.raises(ValueError):
            index_protocols((original, translated.model_copy(update={field: 'other'})))
    with pytest.raises(ValueError):
        index_protocols((translated, original, translated))
    altered = translated.model_dump()
    question = altered['nodes']['effective_cough']
    question['yes'], question['no'] = question['no'], question['yes']
    with pytest.raises(ValueError, match='Transitions'):
        index_protocols((original, Protocol.model_validate(altered)))


def test_language_requires_complete_catalog_and_classifier(monkeypatch):
    fr = french_catalog()
    ar = tuple(variant(p, 'ar') for p in fr)
    for books, adapters in [(fr + ar, {}), (fr + ar[:1], {'ar': SyntheticClassifier('ar')})]:
        monkeypatch.setattr(main, 'load_protocols', lambda: books)
        with TestClient(create_app(Settings(), language_classifiers=adapters)) as client:
            assert client.get('/api/health').json()['languages'] == ['fr']
            assert client.post('/api/sessions').json()['language'] == 'fr'
            response = client.post('/api/sessions', json={'language': 'ar'})
            assert response.status_code == 422 and response.json()['code'] == 'language_unavailable'
            assert client.post('/api/sessions', json={'language': 'xx'}).status_code == 422


def test_unavailable_classifier_never_uses_french_for_a_localized_session(monkeypatch, tmp_path):
    class Unavailable(SyntheticClassifier):
        async def check(self):
            return False

        async def classify(self, text, stage, question=''):
            raise RuntimeError()

    fr = french_catalog()
    books = fr + tuple(variant(p, 'ary') for p in fr)
    monkeypatch.setattr(main, 'load_protocols', lambda: books)
    settings = Settings(session_db_path=str(tmp_path / 'sessions.db'))
    with TestClient(create_app(settings, language_classifiers={'ary': Unavailable('ary')})) as client:
        assert client.get('/api/health').json()['languages'] == ['fr', 'ary']
        result = client.get('/api/health/ready')
        assert result.status_code == 503 and not result.json()['checks']['classifier']
        created = client.post('/api/sessions', json={'language': 'ary'}).json()
        path = '/api/sessions/' + created['session_id']
        message = dict(revision=0, action='message', text='Un adulte s’étouffe')
        view = client.post(path + '/turn', json=message).json()
        assert view['error_code'] == 'classifier_unavailable' and view['record'] is None
    with TestClient(create_app(settings, classifier=FixtureClassifier())) as client:
        message['revision'] = 1
        view = client.post(path + '/turn', json=message).json()
        assert view['language'] == 'ary' and view['error_code'] == 'classifier_unavailable'
        assert view['record'] is None
        paused = client.post(path + '/turn', json=dict(revision=2, action='on_site')).json()
        assert paused['relay'] == 'on_site' and paused['language'] == 'ary'


@pytest.mark.parametrize('engine', ['python', 'langgraph'])
@pytest.mark.parametrize('language', ['ar', 'ary'])
def test_language_isolation_restart_and_report(engine, language, tmp_path, monkeypatch):
    fr = french_catalog()
    books = fr + tuple(variant(p, lang) for p in fr for lang in ('ar', 'ary'))
    monkeypatch.setattr(main, 'load_protocols', lambda: books)
    adapters = {lang: SyntheticClassifier(lang) for lang in ('ar', 'ary')}
    settings = Settings(graph=engine, session_db_path=str(tmp_path / 'sessions.db'))

    def turn(client, path, revision, action, text=''):
        resp = client.post(path + '/turn', json=dict(revision=revision, action=action, text=text))
        assert resp.status_code == 200
        return resp.json()

    with TestClient(create_app(settings, language_classifiers=adapters)) as client:
        default = '/api/sessions/' + client.post('/api/sessions').json()['session_id']
        path = '/api/sessions/' + client.post('/api/sessions', json={'language': language}).json()['session_id']
        initial = turn(client, path, 0, 'message', language)
        assert initial['record']['text'] == f'{language} choking scene'
        assert turn(client, default, 0, 'message', 'Un adulte s’étouffe')['record']['language'] == 'fr'
        pending = turn(client, path, 1, 'message', 'test')
        assert pending['pending'] == 'yes'
    with TestClient(create_app(settings, language_classifiers=adapters)) as client:
        assert client.get(path).json() == pending
        confirmed = turn(client, path, 2, 'confirm')
        assert confirmed['record']['text'] == f'{language} choking adult'
        ref = confirmed['incident_protocol']
        assert ref['language'] == language
        turn(client, path, 3, 'on_site')
        gesture = {'node_id': 'cough_support', 'protocol': ref, 'performed': True}
        assert client.post(path + '/gestures', json=gesture).status_code == 201
        report = client.get(path + '/bilan').json()
        assert report['language'] == report['incident']['language'] == language
        assert report['confirmed_observations'][0]['language'] == language
        assert report['declared_actions']['items'][0]['text'] == f'{language} choking cough_support'
        assert turn(client, path, 4, 'resume')['language'] == language
        assert turn(client, path, 5, 'message', language)['record']['language'] == language


def test_real_catalog_named_edges_and_unique_point_ids():
    protocols = load_protocols()
    indexed = index_protocols(protocols)
    french = indexed['fr']
    declared_languages = sorted(indexed)
    assert declared_languages == ['ar', 'ary', 'fr']

    expected_cards = len(declared_languages) * sum(len(p.nodes) for p in french.values())
    all_point_ids = [point_id(p, node_id) for p in protocols for node_id in p.nodes]
    assert len(all_point_ids) == expected_cards
    assert len(set(all_point_ids)) == expected_cards

    for language in declared_languages:
        assert set(indexed[language]) == set(french)
        for emergency, original in french.items():
            localized = indexed[language][emergency]
            assert localized.id == original.id
            assert localized.version == original.version
            assert localized.source == original.source
            assert localized.approval == 'draft_simulation_only'
            assert localized.entry == original.entry
            assert localized.safety == original.safety
            assert localized.scope.strip()
            assert set(localized.nodes) == set(original.nodes)
            for node_id, ref_node in original.nodes.items():
                node = localized.nodes[node_id]
                assert node.kind == ref_node.kind
                assert node.text.strip()
                assert (node.contact is not None) == (ref_node.contact is not None)
                if ref_node.contact is not None:
                    assert node.contact and node.contact.strip()
                for edge in ('yes', 'no', 'unknown', 'next'):
                    assert getattr(node, edge) == getattr(ref_node, edge)


@pytest.mark.parametrize('engine', ['python', 'langgraph'])
@pytest.mark.asyncio
async def test_all_catalog_transitions_match_across_languages_and_engines(engine):
    if engine == 'langgraph':
        pytest.importorskip('langgraph.graph')
    protocols = load_protocols()
    indexed = index_protocols(protocols)
    primary, extra = protocols[0], tuple((p, JsonRepository(p)) for p in protocols[1:])
    adapters = {lang: FixtureClassifier(lang) for lang in indexed if lang != 'fr'}
    workflow = Workflow(
        primary,
        FixtureClassifier('fr'),
        JsonRepository(primary),
        engine,
        extra,
        adapters,
    )

    french_edge_count = sum(len(n.targets()) for p in indexed['fr'].values() for n in p.nodes.values())
    total_edges = 0
    for language, books in indexed.items():
        for emergency, proto in books.items():
            for node_id, node in proto.nodes.items():
                if node.kind == 'terminal':
                    continue
                actions = ('yes', 'no', 'unknown') if node.kind == 'question' else ('next',)
                for action in actions:
                    expected_target = node.target(action)
                    session = Session(
                        language=language,
                        node=node_id,
                        emergency=emergency,
                        clarifications=0,
                        incident=emergency,
                    )
                    updated, view = await workflow.run(session, action)
                    assert updated.node == expected_target, (language, emergency, node_id, action)
                    assert view.record == payload(proto, expected_target)
                    if action == 'unknown' and expected_target == node_id:
                        escalated, esc_view = await workflow.run(updated, 'unknown')
                        assert escalated.node == proto.safety.referral
                        assert esc_view.record == payload(proto, proto.safety.referral)
                    total_edges += 1
    assert total_edges == len(indexed) * french_edge_count


@pytest.mark.parametrize('language', ['fr', 'ar', 'ary'])
@pytest.mark.asyncio
async def test_mocked_qdrant_verifies_every_card_for_each_language(language):
    books = [p for p in load_protocols() if p.language == language]
    for proto in books:
        points = {
            point_id(proto, node_id): {
                'id': point_id(proto, node_id),
                'payload': payload(proto, node_id),
            }
            for node_id in proto.nodes
        }

        def handler(request, data=points):
            if request.method == 'POST':
                body = json.loads(request.content)
                return httpx.Response(200, json={'result': [data[pid] for pid in body['ids']]})
            pid = request.url.path.rsplit('/', 1)[-1]
            return httpx.Response(200, json={'result': data[pid]})

        repo = QdrantRepository(proto, 'http://qdrant.test', 'synthetic-key', httpx.MockTransport(handler))
        assert await repo.check() is True
        for node_id in proto.nodes:
            assert await repo.get(node_id) == payload(proto, node_id)


@pytest.mark.parametrize(
    'language,emergency,description,yes_nodes,checked_node',
    [
        ('ar', 'bleeding', 'نزيف شديد عند شخص بالغ', ['scene', 'adult', 'breathing', 'wound'], 'object'),
        ('ary', 'bleeding', 'واحد راشد كينزف بزاف', ['scene', 'adult', 'breathing', 'wound'], 'object'),
        ('ar', 'cardiac_arrest', 'شخص بالغ لا يستجيب ولا يتنفس', ['scene', 'adult'], 'response'),
        ('ary', 'cardiac_arrest', 'واحد راشد ما كيردش وما كيتنفسش', ['scene', 'adult'], 'response'),
        ('ar', 'choking', 'شخص بالغ يختنق', ['scene', 'adult', 'choking', 'conscious'], 'effective_cough'),
        ('ary', 'choking', 'واحد راشد كيختنق', ['scene', 'adult', 'choking', 'conscious'], 'effective_cough'),
    ],
)
def test_report_preserves_original_question_text_for_polarity_and_branch_nodes(
    language, emergency, description, yes_nodes, checked_node, tmp_path
):
    proto = index_protocols(load_protocols())[language][emergency]
    settings = Settings(session_db_path=str(tmp_path / f'{language}-{emergency}-polarity.db'))
    with TestClient(create_app(settings)) as client:
        created = client.post('/api/sessions', json={'language': language}).json()
        path = f"/api/sessions/{created['session_id']}"
        state = client.post(
            f'{path}/turn', json={'revision': 0, 'action': 'message', 'text': description}
        ).json()
        for expected_node in yes_nodes:
            assert state['node'] == expected_node
            state = client.post(
                f'{path}/turn', json={'revision': state['revision'], 'action': 'yes'}
            ).json()
        assert state['node'] == checked_node
        assert state['record']['text'] == proto.nodes[checked_node].text
        # Answer no to the checked node (object -> refer, response -> refer, effective_cough -> back_blows)
        after = client.post(
            f'{path}/turn', json={'revision': state['revision'], 'action': 'no'}
        ).json()
        assert after['node'] == proto.nodes[checked_node].target('no')

    with TestClient(create_app(settings)) as client:
        report = client.get(f'{path}/bilan').json()
        assert report['language'] == language
        last_obs = report['confirmed_observations'][-1]
        assert last_obs['node_id'] == checked_node
        assert last_obs['answer'] == 'no'
        assert last_obs['language'] == language
        assert last_obs['question'] == proto.nodes[checked_node].text
