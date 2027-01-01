import assert from 'node:assert/strict';
import test from 'node:test';
import {setImmediate as settle} from 'node:timers/promises';
import {createSession} from '../public/useSession.js';

const intake = {node: 'intake', revision: 0, options: ['message', 'pause', 'change']};
const question = {...intake, node: 'scene', revision: 1, record: {kind: 'question'}};
const paused = {revision: 2, paused: true, relay: 'call', options: ['resume', 'operator', 'close']};

function browser() {
  const storage = new Map();
  globalThis.window = Object.assign(new EventTarget(), {sessionStorage: {
    getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value),
    removeItem: key => storage.delete(key),
  }});
  globalThis.document = Object.assign(new EventTarget(), {visibilityState: 'visible'});
  const responses = [];
  const turns = [];
  const requests = [];
  globalThis.fetch = async (path, options) => {
    if (path === '/api/health') return Response.json({classifier: 'fixture', languages: ['fr', 'ar', 'ary']});
    requests.push([options.method, path.includes('only_if_empty=true')]);
    if (path.endsWith('/turn')) turns.push(JSON.parse(options.body));
    const next = await responses.shift();
    if (typeof next === 'number') return new Response(null, {status: next});
    return Response.json(next);
  };
  const mount = () => {
    const states = [];
    const session = createSession(state => states.push(state));
    return {...session, states, get state() { return states.at(-1); }};
  };
  return {responses, turns, mount, requests};
}

test('une pause interrompt une réponse tardive et réessaie sur la bonne révision', async () => {
  const {responses, turns, mount} = browser();
  const late = Promise.withResolvers();
  responses.push({...intake, session_id: 'test'}, late.promise, 409, question, paused);
  const session = mount();
  await session.restore();
  const reply = session.send('message', 'Exercice');
  session.pauseForCall();
  assert.equal(session.state.busy, 'pause');
  await settle();
  late.resolve(question);
  await reply;
  assert.equal(session.state.view.relay, 'call');
  assert.deepEqual(turns.map(t => [t.action, t.revision]), [['message', 0], ['pause', 0], ['pause', 1]]);
  assert.ok(session.states.every(s => !s.view?.record));
});

test('retour avant la réponse de pause, événements simultanés et relais plus avancé', async () => {
  const {responses, turns, mount} = browser();
  const late = Promise.withResolvers();
  const operator = {...paused, revision: 3, relay: 'operator'};
  responses.push({...question, session_id: 'test'}, late.promise, operator);
  const session = mount();
  const disconnect = session.connect();
  await settle();
  session.pauseForCall();
  document.dispatchEvent(new Event('visibilitychange'));
  window.dispatchEvent(Object.assign(new Event('pageshow'), {persisted: true}));
  await settle();
  late.resolve(paused);
  await settle();
  assert.equal(session.state.view.relay, 'operator');
  assert.equal(turns.length, 1);
  disconnect();
});

test('coupure puis rechargement avant validation de la pause, sans réafficher la fiche', async () => {
  const {responses, turns, mount} = browser();
  responses.push({...question, session_id: 'test'}, 503, question, paused, {...intake, revision: 3});
  const session = mount();
  await session.restore();
  session.pauseForCall();
  await settle();
  assert.ok(session.state.error && session.state.callPending);
  assert.equal(session.state.view, null);
  const restored = mount();
  await restored.restore();
  assert.equal(restored.state.view.relay, 'call');
  assert.ok(restored.states.every(s => !s.view?.record));
  await restored.send('resume');
  assert.equal(restored.state.view.revision, 3);
  assert.deepEqual(turns.map(t => t.action), ['pause', 'pause', 'resume']);
});

test('une intention en attente ne rouvre ni une clôture ni une session expirée', async () => {
  for (const result of [404, {...paused, relay: 'closed', options: []}]) {
    const {responses, turns, mount} = browser();
    responses.push({...question, session_id: 'test'}, 503, result, {...intake, session_id: 'new'});
    const session = mount();
    await session.restore();
    session.pauseForCall();
    await settle();
    const restored = mount();
    await restored.restore();
    assert.equal(restored.state.view.relay, result.relay);
    assert.equal(restored.state.callPending, false);
    assert.equal(turns.length, 1);
  }
});

test('lieu et bilan indépendants des tours, requêtes tardives isolées', async () => {
  const {responses, turns, mount} = browser();
  const late = Promise.withResolvers();
  responses.push({...intake, session_id: 'test'}, late.promise, 503, question, 204, {...intake, session_id: 'new'});
  const session = mount();
  await session.restore();
  const old = session.getBilan();
  await assert.rejects(session.getLocation(), {status: 503});
  await session.send('message', 'Exercice');
  assert.equal(session.state.view.revision, 1);
  assert.deepEqual(turns, [{revision: 0, action: 'message', text: 'Exercice'}]);
  await session.start();
  late.resolve({location: {address: 'Test'}});
  await assert.rejects(old, /remplacée/);
  assert.equal(session.state.view.revision, 0);
});

test('une session supprimée détectée depuis le bilan masque aussi le guidage', async () => {
  const {responses, mount} = browser();
  responses.push({...question, session_id: 'test'}, 404);
  const session = mount();
  await session.restore();
  await assert.rejects(session.getBilan(), {status: 404});
  assert.equal(session.state.view, null);
  assert.match(session.state.error, /expirée/);
});

test('le relais direct interrompt un tour, sans pause d’appel, même après conflit', async () => {
  const {responses, turns, mount} = browser();
  const late = Promise.withResolvers();
  const active = {...intake, session_id: 'test', options: [...intake.options, 'on_site']};
  const operator = {...paused, relay: 'operator', options: ['resume', 'on_site', 'close']};
  const onSite = {...operator, revision: 3, relay: 'on_site', options: ['resume', 'close']};
  responses.push(active, late.promise, 409, operator, onSite);
  const session = mount();
  await session.restore();
  const reply = session.send('message', 'Exercice');
  const interrupt = session.send('on_site');
  assert.ok(session.state.relayPending && !session.state.callPending);
  await interrupt;
  late.resolve(question);
  await reply;
  assert.equal(session.state.view.relay, 'on_site');
  assert.deepEqual(turns.map(t => t.action), ['message', 'on_site', 'on_site']);
});

test('un relais sans appel survit à la coupure et ne rétrograde pas une prise en charge', async () => {
  const {responses, turns, mount} = browser();
  const active = {...question, options: ['operator', 'on_site', 'pause']};
  responses.push({...active, session_id: 'test'}, 503, active, {...paused, relay: 'operator'});
  const session = mount();
  await session.restore();
  await session.send('operator');
  assert.ok(session.state.error && session.state.relayPending && !session.state.callPending);
  const restored = mount();
  await restored.restore();
  assert.equal(restored.state.view.relay, 'operator');
  assert.ok(restored.states.every(s => !s.view?.record));
  assert.deepEqual(turns.map(t => t.action), ['operator', 'operator']);
});

test('seule une déclaration explicite envoie le geste avec sa référence exacte', async () => {
  const {responses, mount} = browser();
  const record = {kind: 'instruction', protocol_id: 'demo', version: 'v1', language: 'fr', node_id: 'step'};
  responses.push({session_id: 'test', record, incident: 'choking', options: ['next'], revision: 3});
  const session = mount();
  await session.restore();
  const card = session.state.view.record;
  const writes = [];
  globalThis.fetch = async (path, opts) => {
    writes.push([path.split('/').at(-1), JSON.parse(opts.body)]);
    return Response.json({...question, revision: 4});
  };
  await session.declareGesture(card);
  await session.send('next');
  await assert.rejects(session.declareGesture(card));
  assert.deepEqual(writes, [
    ['gestures', {node_id: 'step', emergency: 'choking', performed: true,
      protocol: {id: 'demo', version: 'v1', language: 'fr'}}],
    ['turn', {revision: 3, action: 'next', text: ''}],
  ]);
});

test('la langue de l’interface ne remplace ni le parcours en cours ni sa session', async () => {
  for (const languages of [['fr'], ['fr', 'ar', 'ary']]) {
    const {mount} = browser();
    const requests = [];
    globalThis.fetch = async (path, options) => {
      if (path === '/api/health') return Response.json({classifier: 'fixture', languages});
      requests.push(options.method);
      if (options.method === 'DELETE') return new Response(null, {status: 204});
      if (options.method === 'GET') return Response.json({...question, language: 'fr'});
      const {language} = JSON.parse(options.body);
      assert.ok(languages.includes(language));
      return Response.json({...intake, language, session_id: 'test'});
    };
    const session = mount();
    await session.restore();
    if (languages.includes('ary')) session.setActivity('draft', true);
    await session.selectLanguage('ary');
    assert.equal(session.state.language, 'ary');
    assert.equal(session.state.view.language, 'fr');
    assert.deepEqual(requests, ['POST']);
    const reloaded = mount();
    await reloaded.restore();
    assert.equal(reloaded.state.language, 'ary');
    assert.equal(reloaded.state.view.language, 'fr');
    await reloaded.start();
    assert.equal(reloaded.state.view.language, languages.includes('ary') ? 'ary' : 'fr');
    assert.deepEqual(requests, ['POST', 'GET', 'DELETE', 'POST']);
  }
});

test('à l’accueil la langue disponible remplace une seule fois la session vierge', async () => {
  const {mount, responses, requests} = browser();
  responses.push({...intake, language: 'fr', session_id: 'old'}, 204,
    {...intake, language: 'ary', session_id: 'new'});
  const session = mount();
  await session.restore();
  assert.deepEqual(session.resetWarnings(), []);
  const switching = session.selectLanguage('ary');
  await session.start();
  await switching;
  await session.selectLanguage('ary');
  assert.equal(session.state.view.language, 'ary');
  assert.deepEqual(requests, [['POST', false], ['DELETE', true], ['POST', false]]);
});

test('brouillons, dictée, bilan et interaction passée empêchent le remplacement automatique', async () => {
  for (const [name, warning] of [['draft', 'eraseDraft'], ['placeDraft', 'eraseDraft'],
    ['voice', 'stopVoice'], ['report', 'eraseReport']]) {
    const {mount, responses, requests} = browser();
    responses.push({...intake, language: 'fr', session_id: 'old'});
    const session = mount();
    await session.restore();
    session.setActivity(name, true);
    await session.selectLanguage('ar');
    assert.deepEqual(session.resetWarnings(), [warning]);
    session.setActivity(name, false);
    await session.selectLanguage('ary');
    assert.equal(session.state.view.language, 'fr');
    assert.deepEqual(requests, [['POST', false]]);
  }
});

test('lieu à révision zéro, y compris après restauration et en cas de lecture impossible', async () => {
  const {mount, responses, requests} = browser();
  const fresh = {...intake, language: 'fr'};
  responses.push({...fresh, session_id: 'old'}, {confirmed: true}, fresh, {confirmed: true}, fresh, 503);
  const session = mount();
  await session.restore();
  await session.saveLocation({confirmed: true, landmark: 'Test'});
  await session.selectLanguage('ar');
  assert.deepEqual(session.resetWarnings(), ['erasePlace']);
  for (const warning of ['erasePlace', 'erasePossiblePlace']) {
    const restored = mount();
    await restored.restore();
    await restored.selectLanguage('ary');
    assert.deepEqual(restored.resetWarnings(), [warning]);
    assert.equal(restored.state.view.language, 'fr');
  }
  assert.deepEqual(requests.map(([method]) => method), ['POST', 'PUT', 'GET', 'GET', 'GET', 'GET']);
});

test('une opération en cours garde sa session lors du changement de langue', async () => {
  for (const operation of [s => s.getBilan(), s => s.send('message', 'Test'), s => s.restore()]) {
    const {mount, responses, requests} = browser();
    const late = Promise.withResolvers();
    responses.push({...intake, language: 'fr', session_id: 'old'}, late.promise);
    const session = mount();
    await session.restore();
    const running = operation(session);
    await session.selectLanguage('ar');
    late.resolve({...question, language: 'fr'});
    await running;
    assert.equal(session.state.language, 'ar');
    assert.equal(session.state.view.language, 'fr');
    assert.equal(requests.length, 2);
  }
});

test('si un autre onglet a enregistré un lieu, le conflit recharge la session intacte', async () => {
  const {mount, responses, requests} = browser();
  const fresh = {...intake, language: 'fr'};
  responses.push({...fresh, session_id: 'old'}, 409, fresh, {confirmed: true});
  const session = mount();
  await session.restore();
  await session.selectLanguage('ary');
  assert.deepEqual(session.resetWarnings(), ['erasePlace']);
  assert.equal(session.state.view.language, 'fr');
  assert.deepEqual(requests, [['POST', false], ['DELETE', true], ['GET', false], ['GET', false]]);
});

test('un appel pendant le changement automatique suspend le nouveau parcours', async () => {
  const {mount, responses, turns} = browser();
  const late = Promise.withResolvers();
  responses.push({...intake, session_id: 'old'}, late.promise, {...intake, language: 'ar', session_id: 'new'}, paused);
  const session = mount();
  await session.restore();
  const switching = session.selectLanguage('ar');
  session.pauseForCall();
  late.resolve(204);
  await switching;
  assert.equal(session.state.view.relay, 'call');
  assert.deepEqual(turns.map(turn => turn.action), ['pause']);
});

test('le relais interrompt une pause bloquée sans attendre le retour du composeur', async () => {
  const {mount, responses, turns} = browser();
  const late = Promise.withResolvers();
  const active = {...question, session_id: 'old', options: ['pause', 'operator', 'on_site', 'close']};
  responses.push(active, late.promise, {...paused, relay: 'operator'});
  const session = mount();
  await session.restore();
  session.pauseForCall();
  await session.send('operator');
  late.resolve(paused);
  await settle();
  assert.equal(session.state.view.relay, 'operator');
  assert.deepEqual(turns.map(turn => turn.action), ['pause', 'operator']);
});

test('l’historique rattache chaque réponse directe ou confirmée à la bonne observation', async () => {
  const {mount, responses} = browser();
  const first = {node_id: 'response', answer: 'yes'};
  const second = {node_id: 'breathing', answer: 'no'};
  const card = {...question, options: ['message', 'yes']};
  responses.push({...card, session_id: 'old'},
    {...card, revision: 2, observations: [first]},
    {...card, revision: 3, pending: 'no', options: ['confirm'], observations: [first]},
    {...card, revision: 4, observations: [first, second]});
  const session = mount();
  await session.restore();
  await session.send('yes');
  await session.send('message', 'Elle respire normalement');
  await session.send('confirm');
  const [direct, draft, confirmed] = session.state.replies;
  assert.deepEqual(direct.observation, first);
  assert.equal(draft.observation, undefined);
  assert.equal(draft.text, 'Elle respire normalement');
  assert.deepEqual(confirmed.observation, second);
});
