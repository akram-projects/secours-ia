import assert from 'node:assert/strict';
import test from 'node:test';
import {locate, locationDraft, locationInput, confirmLocation} from '../public/location.js';
import {bilanSections, bilanText, locationLines} from '../public/bilan.js';

test('GPS volontaire, coordonnées nulles valides et réponse tardive ignorée', () => {
  globalThis.window = {isSecureContext: true};
  let request;
  Object.defineProperty(navigator, 'geolocation', {configurable: true, value: {
    getCurrentPosition(success, failure, options) { request = {success, failure, options}; },
  }});
  const calls = [];
  const collect = value => calls.push(value);
  const cancel = locate(collect, collect);
  assert.equal(request.options.timeout, 10000);
  const position = {coords: {latitude: 0, longitude: 0, accuracy: 0}};
  cancel();
  request.success(position);
  assert.deepEqual(calls, []);
  locate(collect, collect);
  request.success(position);
  request.failure({code: 3});
  assert.deepEqual(calls, [{latitude: 0, longitude: 0, accuracy_m: 0}]);
});

test('erreurs GPS sans lieu inventé', () => {
  globalThis.window = {isSecureContext: true};
  function check(api, message) {
    Object.defineProperty(navigator, 'geolocation', {configurable: true, value: api});
    let result;
    locate(assert.fail, error => { result = error; });
    assert.match(result, message);
  }
  check(null, /indisponible/);
  check({getCurrentPosition() { throw new Error(); }}, /indisponible/);
  check({getCurrentPosition(ok) { ok({coords: {latitude: 91, longitude: 0}}); }}, /indisponible/);
  for (const [code, message] of [[1, /refusé/], [2, /indisponible/], [3, /dépassé/]]) {
    check({getCurrentPosition(ok, fail) { fail({code}); }}, message);
  }
  window.isSecureContext = false;
  check(null, /sécurisée/);
});

test('le remplacement ne reprend que les champs de lieu voulus', () => {
  const empty = locationDraft(null);
  for (const address of ['', '  ', 'a'.repeat(301)]) {
    assert.equal(locationInput({...empty, address}), null);
    assert.equal(locationInput({...empty, landmark: address}), null);
  }
  for (const field of ['address', 'landmark']) {
    assert.deepEqual(locationInput({...empty, [field]: ' Fictif '}), {[field]: 'Fictif', confirmed: true});
  }
  const gps = {latitude: 0, longitude: 0, accuracy_m: 0};
  const draft = locationDraft({...gps, source: 'gps', updated_at: 100, confirmed: true});
  assert.deepEqual(locationInput(draft), {...gps, confirmed: true});
  assert.deepEqual(locationInput({...draft, landmark: 'Test'}), {...gps, landmark: 'Test', confirmed: true});
  assert.deepEqual(locationInput({...draft, gps: null, address: 'Test'}), {address: 'Test', confirmed: true});
  assert.deepEqual(locationLines({...gps, confirmed: false}), ['Lieu inconnu']);
});

test('le texte du bilan conserve les questions historiques, répétitions et réserves', () => {
  const old = {emergency: 'bleeding', answer: 'no', question: null};
  const current = {emergency: 'choking', question: 'Question enregistrée ?', answer: 'yes'};
  const data = {
    session_status: 'paused', revision: 7, generated_at: 1000,
    clinical_ready: false, disclaimer: 'Simulation uniquement',
    location: {confirmed: false, address: 'Brouillon'},
    incident: {status: 'identified', label: 'Libellé du serveur'},
    care_status: {code: 'call_in_progress_unknown_outcome', label: 'Issue inconnue'},
    confirmed_observations: [old, current, current],
    declared_actions: {status: 'none_declared', items: [], note: 'Réserve du serveur'},
    history: ['Message privé'],
  };
  const text = bilanText(bilanSections(data));
  for (const expected of ['Simulation uniquement', 'Lieu inconnu', 'Libellé du serveur', 'Issue inconnue',
    'Aucun geste déclaré', 'Réserve du serveur', 'Session suspendue', 'Révision 7']) {
    assert.ok(text.includes(expected));
  }
  assert.doesNotMatch(text, /Brouillon|Message privé/);
  assert.match(text, /Question d’origine indisponible.*Non\n2\. .*Question enregistrée.*Oui\n3\. .*Question enregistrée.*Oui/);
  data.declared_actions = {status: 'declared', note: 'Réserve du serveur',
    items: [{emergency: 'bleeding', declared_at: 200000, text: 'Geste déclaré'}]};
  const withAction = bilanText(bilanSections(data));
  assert.match(withAction, /1970.*Hémorragie.*Geste déclaré/);
  assert.doesNotMatch(withAction, /Aucun geste déclaré/);
});

test('un PUT interrompu est vérifié, jamais rejoué, sans confondre zéro et une absence', async () => {
  const input = {latitude: 0, longitude: 0, confirmed: true};
  let writes = 0;
  async function interrupted() {
    writes++;
    throw new DOMException('Délai dépassé', 'AbortError');
  }
  const saved = {...input, updated_at: 5, address: null, landmark: null, accuracy_m: null};
  const verified = await confirmLocation(input, interrupted, async () => saved);
  assert.deepEqual(verified, {location: saved, confirmed: true});
  assert.equal(writes, 1);
  for (const other of [{confirmed: false}, {...saved, landmark: 'Ancien'}, {...saved, longitude: null}]) {
    const result = await confirmLocation(input, interrupted, async () => other);
    assert.deepEqual(result, {location: other, confirmed: false});
  }
});

test('le bilan et sa copie contextualisent uniquement les observations de version connue', () => {
  const entry = {emergency: 'cardiac_arrest', protocol_id: 'cardiac_arrest_adult_simple',
    protocol_version: '0.2.1-demo', node_id: 'response', question: 'Question originale ?', answer: 'yes'};
  const sections = bilanSections({
    session_status: 'active', revision: 8, generated_at: 1000, disclaimer: 'Simulation',
    incident: {status: 'identified', label: 'Test'}, care_status: {label: 'Test'},
    confirmed_observations: [entry, {...entry, answer: 'no'}, {...entry, protocol_version: 'ancienne'},
      {...entry, question: null}],
    declared_actions: {status: 'none_declared', note: 'Test'},
  });
  const lines = sections.find(([title]) => title === 'Réponses confirmées')[1];
  assert.match(lines[0], /Question originale .*Elle ne réagit pas$/);
  assert.match(lines[1], /Question originale .*Elle réagit$/);
  assert.match(lines[2], /Question originale .*Oui$/);
  assert.match(lines[3], /indisponible.*Oui$/);
  assert.ok(bilanText(sections).includes(lines.join('\n')));
});
