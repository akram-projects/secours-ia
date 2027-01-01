"""S3-06. Mesurer la simulation locale sans réseau, micro, modèle ni données réelles."""

import io
import json
import os
import sys
import time
import wave
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from app.classifier import FixtureClassifier
from app.config import Settings
from app.transcribe import FixtureTranscriber


CASES = {
    'bleeding': {
        'fr': 'Un adulte saigne abondamment du bras',
        'ar': 'نزيف شديد عند شخص بالغ',
        'ary': 'واحد راشد كينزف بزاف',
    },
    'cardiac_arrest': {
        'fr': 'Un adulte ne respire plus',
        'ar': 'شخص بالغ لا يستجيب ولا يتنفس',
        'ary': 'واحد راشد ما كيردش وما كيتنفسش',
    },
    'choking': {
        'fr': 'Un adulte s’étouffe',
        'ar': 'شخص بالغ يختنق',
        'ary': 'واحد راشد كيختنق',
    },
}


class TimedFixture(FixtureClassifier):
    """Chronométrer uniquement la classification appelée par le vrai tour d’entrée."""

    elapsed_ms = None

    async def classify(self, text, stage, question=''):
        start = time.perf_counter_ns()
        result = await super().classify(text, stage, question)
        self.elapsed_ms = (time.perf_counter_ns() - start) / 1_000_000
        return result


def silence():
    data = io.BytesIO()
    with wave.open(data, 'wb') as audio:
        audio.setparams((1, 2, 16000, 0, 'NONE', 'NONE'))
        audio.writeframes(bytes(32000))
    return data.getvalue()


def measure(client, classifier, incident, language, description, mode, audio):
    session = client.post('/api/sessions', json={'language': language})
    assert session.status_code == 201
    path = '/api/sessions/' + session.json()['session_id']
    transcription_ms = None
    if mode == 'voice':
        response = client.post('/api/transcriptions', data={'language': language},
                               files={'audio': ('simulation.wav', audio, 'audio/wav')})
        assert response.status_code == 200
        draft = response.json()
        assert draft['language'] == language and draft['text'] == description
        assert client.get(path).json()['revision'] == 0
        transcription_ms = draft['latency_ms']
        description = draft['text']

    classifier.elapsed_ms = None
    start = time.perf_counter_ns()
    result = client.post(path + '/turn', json={
        'action': 'message', 'text': description, 'revision': 0,
    })
    turn_ms = (time.perf_counter_ns() - start) / 1_000_000
    assert result.status_code == 200
    view = result.json()
    assert not view['error'] and view['node'] == 'scene'
    record = view['record']
    assert record['language'] == language and record['protocol_id'] == incident + '_adult_simple'
    assert classifier.elapsed_ms is not None
    assert client.delete(path).status_code == 204
    return {
        'incident': incident, 'language': language, 'mode': mode,
        'transcription_fixture_ms': transcription_ms,
        'classification_fixture_ms': round(classifier.elapsed_ms, 4),
        'turn_ms': round(turn_ms, 3),
    }


def main():
    # L'import de app.main ouvre aussi l'application ASGI par défaut.
    os.environ.update(SESSION_DB_PATH=':memory:', CLASSIFIER='fixture', TRANSCRIBER='fixture',
                      ALLOW_SYNTHETIC_CLOUD='0', GRAPH_ENGINE='python', PROTOCOL_REPOSITORY='json')
    from app.main import create_app

    audio = silence()
    classifiers = {lang: TimedFixture(lang) for lang in ('fr', 'ar', 'ary')}
    transcriber = FixtureTranscriber()
    app = create_app(Settings(), classifier=classifiers['fr'],
                     language_classifiers={k: classifiers[k] for k in ('ar', 'ary')},
                     transcriber=transcriber)
    with TestClient(app) as client:
        for run in range(1, 6):
            for incident, descriptions in CASES.items():
                transcriber.texts = descriptions
                for language, description in descriptions.items():
                    for mode in ('text', 'voice'):
                        result = measure(client, classifiers[language], incident, language,
                                         description, mode, audio)
                        print(json.dumps({'run': run, **result}))


if __name__ == '__main__':
    main()
