import assert from 'node:assert/strict';
import test from 'node:test';
import {setImmediate as settle} from 'node:timers/promises';
import {audioSource} from '../public/playback.js';
import {createVoice} from '../public/voice.js';
import {speechGate, watchSpeech} from '../public/speech.js';

const ref = {protocol_id: 'demo', version: '0.1-demo', language: 'fr', node_id: 'test'};
const clip = {...ref, file: 'demo/0.1-demo/fr/test.mp3'};
const question = {...ref, kind: 'question'};
const view = {node: ref.node_id, record: question, options: ['message'], language: 'fr'};

function setup(overrides = {}, {enabled = true, automatic = true, reject = false, denied = false} = {}) {
  const log = {players: [], grants: 0, tracks: 0, statuses: [], draft: ''};
  globalThis.document = {visibilityState: 'visible'};
  globalThis.window = {
    isSecureContext: true,
    Audio: class {
      constructor() { log.players.push(this); }
      play() {
        assert.equal(log.tracks, 0);
        this.playing = true;
        this.onplaying();
        if (reject) return Promise.reject(new Error('Autoplay'));
      }
      pause() { this.playing = false; }
      removeAttribute(name) { delete this[name]; }
      load() {}
    },
    MediaRecorder: class {
      start() { this.state = 'recording'; }
      stop() { this.state = 'inactive'; }
    },
  };
  Object.defineProperty(navigator, 'mediaDevices', {configurable: true, value: {
    async getUserMedia() {
      assert.ok(log.players.every(p => !p.playing));
      log.grants++;
      log.tracks++;
      return {getTracks: () => [{stop() { log.tracks--; }}]};
    },
  }});
  const voice = createVoice({
    view: {...view, ...overrides}, enabled, automatic, microphoneDenied: {current: denied},
    catalog: [clip],
    status: status => log.statuses.push(status), onText: text => { log.draft = text; },
    hasDraft: () => !!log.draft,
  });
  return {voice, log};
}

test('seule une correspondance locale unique et exacte permet la lecture', () => {
  assert.equal(audioSource(question, [clip]), '/audio/' + clip.file);
  for (const key of Object.keys(ref)) {
    assert.equal(audioSource({...question, [key]: 'other'}, [clip]), null);
  }
  for (const file of ['../a.mp3', '/a.mp3', 'https://test/a.wav', 'abc/a?token', 'a/../b.wav', 'bad.js']) {
    assert.equal(audioSource(question, [{...clip, file}]), null);
  }
  assert.equal(audioSource(question, [clip, clip]), null);
  assert.equal(audioSource(question, []), null);
  assert.equal(audioSource({...question, kind: 'terminal'}, [clip]), null);
});

test('lecture, répétition, écoute et interruption sans chevauchement', async () => {
  const {voice, log} = setup();
  voice.begin();
  const first = log.players[0];
  const delayed = first.onended;
  assert.equal(first.src, '/audio/' + clip.file);
  assert.equal(log.grants, 0);
  voice.read();
  assert.ok(!first.playing);
  delayed();
  assert.equal(log.grants, 0);
  log.players[1].onended();
  await settle();
  assert.equal(log.tracks, 1);
  voice.read();
  assert.equal(log.tracks, 0);
  const last = log.players[2];
  const late = last.onended;
  voice.cancel();
  assert.ok(!last.playing && !last.src);
  late();
  assert.equal(log.grants, 1);
  assert.equal(log.tracks, 0);
});

test('aucune écoute automatique après une consigne, en lecture seule ou pendant la correction', async () => {
  for (const [overrides, settings] of [
    [{record: {...question, kind: 'instruction'}}, {}], [{}, {enabled: false}], [{}, {automatic: false}],
  ]) {
    const {voice, log} = setup(overrides, settings);
    voice.begin();
    if (settings.automatic === false) {
      assert.equal(log.players.length, 0);
      voice.read();
    }
    log.players[0].onended();
    await settle();
    assert.equal(log.grants, 0);
  }
  const {voice, log} = setup();
  log.draft = 'Correction';
  voice.begin();
  assert.equal(log.players.length, 0);
  voice.read();
  log.players[0].onended();
  assert.equal(log.grants, 0);
  assert.equal(log.draft, 'Correction');
});

test('pas de lecture automatique sur confirmation, pause, erreur ou page masquée', () => {
  for (const state of [{pending: 'yes'}, {paused: true}, {error: true}, {options: []}]) {
    const {voice, log} = setup(state);
    voice.begin();
    assert.equal(log.players.length + log.grants, 0);
  }
  const {voice, log} = setup();
  document.visibilityState = 'hidden';
  voice.begin();
  voice.start();
  assert.equal(log.players.length + log.grants, 0);
});

test('lecture refusée ou fiche absente · pas de micro automatique, dictée manuelle disponible', async () => {
  for (const state of [{}, {record: {...question, language: 'ar'}}, {record: {...question, version: '2'}}]) {
    const {voice, log} = setup(state, {reject: true});
    voice.begin();
    await settle();
    assert.equal(log.statuses.at(-1), 'audioError');
    assert.equal(log.grants, 0);
    voice.start();
    await settle();
    assert.equal(log.tracks, 1);
    voice.cancel();
    assert.equal(log.tracks, 0);
  }
});

test('mode vocal · dictée à l’accueil et arrêt de la lecture avant le micro manuel', async () => {
  for (const state of [{node: 'intake', record: null}, {}]) {
    const {voice, log} = setup(state);
    voice.begin();
    if (!state.node) voice.start();
    await settle();
    assert.equal(log.tracks, 1);
    assert.ok(log.players.every(p => !p.playing));
    voice.cancel();
    assert.equal(log.tracks, 0);
  }
});

test('un refus précédent exige une nouvelle demande manuelle, même en mode vocal', async () => {
  const {voice, log} = setup({}, {denied: true});
  voice.begin();
  log.players[0].onended();
  await settle();
  assert.equal(log.grants, 0);
  voice.start();
  await settle();
  assert.equal(log.tracks, 1);
  voice.cancel();
  assert.equal(log.tracks, 0);
});

test('détection locale · bruit isolé, pause brève, reprise et fin de parole', () => {
  const noise = speechGate();
  assert.equal(noise(.25, 500), null);
  assert.equal(noise(0, 5900), null);
  assert.equal(noise(0, 6000), 'silent');
  const speech = speechGate();
  for (const [level, ms] of [[.05, 100], [.06, 180], [0, 900], [.04, 1000], [.04, 1080], [0, 2179]]) {
    assert.equal(speech(level, ms), null);
  }
  assert.equal(speech(.001, 2180), 'done');
});

test('analyse locale · arrêt du contexte audio et de la source, secours sans Web Audio', () => {
  let closed = 0, disconnected = 0;
  globalThis.window = {};
  assert.equal(watchSpeech({}, assert.fail), undefined);
  window.AudioContext = class {
    createAnalyser() { return {}; }
    createMediaStreamSource() { return {connect() {}, disconnect() { disconnected++; }}; }
    async close() { closed++; }
  };
  const dispose = watchSpeech({}, assert.fail);
  dispose();
  dispose();
  assert.equal(disconnected, 1);
  assert.equal(closed, 1);
});

test('catalogue partiel · la disponibilité suit la langue du parcours', async () => {
  // setup installe une seule référence française.
  for (const language of ['ar', 'ary']) {
    const {voice, log} = setup({language, record: {...question, language}}, {enabled: false});
    assert.equal(voice.hasRecordings, false);
    assert.equal(voice.source, null);
    voice.begin();
    await settle();
    assert.equal(log.players.length + log.grants, 0);
  }
  const {voice, log} = setup({}, {enabled: false});
  assert.equal(voice.hasRecordings, true);
  voice.begin();
  assert.equal(log.players[0].src, '/audio/' + clip.file);
  log.players[0].onended();
  await settle();
  assert.equal(log.grants, 0);
});

test('répéter une question en attente de confirmation ne réactive pas le micro', async () => {
  const {voice, log} = setup({pending: 'yes'});
  voice.read();
  log.players[0].onended();
  await settle();
  assert.equal(log.grants, 0);
});

test('ouvrir la confirmation arrête une dictée ou une lecture, sans reprise automatique', async () => {
  const previousReact = globalThis.React;
  const {useVoiceMode} = await import('../public/voice.js');
  try {
    for (const automatic of [false, true]) {
      const {voice, log} = setup({}, {automatic});
      const session = {view, t: {}, restored: 1};
      let choice = automatic ? {restored: 1, t: session.t} : null;
      globalThis.React = {
        useRef: current => ({current}),
        useState: () => [choice, value => { choice = value; }],
        useLayoutEffect() {},
      };
      const mode = useVoiceMode(session);
      mode.cancelCurrent.current = voice.cancel;
      if (automatic) voice.begin();
      else voice.start();
      await settle();
      assert.equal(log.tracks, automatic ? 0 : 1);
      const last = log.players.at(-1);
      const delayed = last?.onended;
      mode.stop();
      delayed?.();
      await settle();
      assert.equal(choice, null);
      assert.equal(log.tracks, 0);
      assert.equal(log.grants, automatic ? 0 : 1);
      assert.ok(!last?.playing);
    }
  } finally {
    globalThis.React = previousReact;
  }
});
