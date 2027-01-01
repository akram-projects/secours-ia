"""Synthetic variants only. No translated first-aid content or external provider."""

import pytest
from fastapi.testclient import TestClient

import app.main as main
import app.protocol as protocol_module
from app.classifier import FixtureClassifier
from app.config import Settings
from app.main import create_app
from app.protocol import Protocol, index_protocols, load_protocols, point_id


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
