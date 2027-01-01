import assert from 'node:assert/strict';
import test from 'node:test';
import {examples, languages, observationLabel, ui} from '../public/i18n.js';
import {bilanSections, bilanText} from '../public/bilan.js';

test('libellés complets et messages fixes dans les trois langues', () => {
  assert.deepEqual(Object.keys(languages), ['fr', 'ar', 'ary']);
  assert.equal(ui('xx'), ui('fr'));
  for (const lang of ['ar', 'ary']) {
    const t = ui(lang);
    for (const [key, value] of Object.entries(t)) {
      if (key !== 'languageCode' && key !== 'translate') {
        assert.match(value, /[\u0600-\u06ff]/, key);
      }
    }
    assert.match(t.translate('Session expirée. Réessayez pour démarrer une nouvelle simulation.'), /[\u0600-\u06ff]/);
    assert.equal(t.translate('Message serveur inédit'), 'Message serveur inédit');
  }
});

test('bilan traduit sans réécrire les saisies, les questions ou les gestes', () => {
  const data = {
    session_status: 'paused', revision: 5, generated_at: 100,
    disclaimer: 'Synthèse de simulation — ne constitue pas un constat médical.',
    location: {confirmed: true, address: 'Adresse saisie', latitude: 0, longitude: -1.5},
    incident: {status: 'identified', label: 'Étouffement'},
    care_status: {code: 'operator_guided', label: 'Guidage par un opérateur des secours'},
    confirmed_observations: [{emergency: 'choking', question: 'Question enregistrée', answer: 'no'}],
    declared_actions: {status: 'declared', note: 'Réserve spécifique',
      items: [{emergency: 'choking', declared_at: 100, text: 'Geste enregistré'}]},
  };
  for (const lang of Object.keys(languages)) {
    const t = ui(lang);
    const text = bilanText(bilanSections(data, t));
    for (const value of [t.report, t.no, t.choking, 'Adresse saisie', 'Question enregistrée',
      'Geste enregistré', 'Réserve spécifique', '-1.5']) assert.ok(text.includes(value));
  }
});

function findElements(node, predicate, out = []) {
  if (!node || typeof node !== 'object') return out;
  if (Array.isArray(node)) {
    for (const child of node) findElements(child, predicate, out);
    return out;
  }
  if (predicate(node)) out.push(node);
  if (node.props?.children != null) findElements(node.props.children, predicate, out);
  return out;
}

test('exemples dans la langue du parcours et réponses dans celle de l’interface', async () => {
  const previousReact = globalThis.React;
  try {
    globalThis.React = {
      Fragment: Symbol('Fragment'),
      createElement: (type, props, ...children) => ({type, props: {...(props || {}), children}}),
    };
    const {Responses, Recent} = await import('../public/components.js');
    const {VoiceControls} = await import('../public/voice.js');
    const renderResponses = ({view, t, initialText = '', transcription = false}) => {
      const states = [initialText, ''];
      let stateIndex = 0;
      const updates = [];
      let focused = 0;
      const sent = [];
      const fieldRef = {current: {focus() { focused++; }}};
      globalThis.React.useState = init => {
        const i = stateIndex++;
        if (i >= states.length) states[i] = typeof init === 'function' ? init() : init;
        return [states[i], value => { updates.push([i, value]); }];
      };
      globalThis.React.useRef = () => fieldRef;
      globalThis.React.useLayoutEffect = () => {};
      globalThis.React.useMemo = factory => factory();
      const tree = Responses({
        view, health: {classifier: 'fixture', transcription},
        mode: {active: false, microphoneDenied: {current: false}},
        send: action => sent.push(action), t,
      });
      const buttons = findElements(tree, el => el.type === 'button' && el.props.className === 'example');
      const choices = findElements(tree, el => el.type === 'button' && view.options.includes(el.props.key));
      return {tree, buttons, updates, choices, sent, get focused() { return focused; }};
    };

    const cases = [
      [{node: 'intake', options: ['message'], language: 'fr'}, ui('ar'), examples.fr],
      [{node: 'intake', options: ['message'], language: 'ar'}, ui('fr'), examples.ar],
      [{node: 'intake', options: ['message'], language: 'ary'}, ui('ar'), examples.ary],
      [{node: 'intake', options: ['message']}, ui('ary'), examples.fr],
    ];
    for (const [view, t, expected] of cases) {
      const {tree} = renderResponses({view, t, transcription: true});
      const [composer, voice, examplesPanel] = findElements(tree, el =>
        el.type === VoiceControls || ['composer', 'examples'].includes(el.props.className));
      assert.equal(examplesPanel.type, 'details');
      assert.ok(!examplesPanel.props.open);
      assert.equal(examplesPanel.props.children[0].type, 'summary');
      const [mic] = findElements(composer, el => el.type === 'button');
      assert.equal(mic.props.type, 'button');
      assert.ok(mic.props.children.includes(t.mic));
      const [toggle] = findElements(VoiceControls(voice.props), el => el.type === 'button');
      assert.equal(toggle.props['aria-pressed'], false);
      assert.ok(toggle.props.children.includes(t.voiceOn));
      const playback = renderResponses({view, t});
      const [controls] = findElements(playback.tree, el => el.type === VoiceControls);
      const [play] = findElements(VoiceControls(controls.props), el => el.type === 'button');
      assert.ok(play.props.children.includes(t.playbackOnly));
      assert.equal(findElements(playback.tree, el => el.props.className === 'dictate').length, 0);
      controls.props.voice.mode.active = true;
      const [hint] = findElements(VoiceControls(controls.props), el => el.props.id === 'voice-hint');
      assert.ok(hint.props.children.includes(t.playbackHint));
      const draft = renderResponses({view, t, initialText: 'Test', transcription: true});
      const [send] = findElements(draft.tree, el => el.type === 'button');
      assert.equal(send.props.type, 'submit');
      assert.equal(send.props.disabled, false);
      assert.equal(draft.buttons.length, 0);

      assert.deepEqual(Object.keys(expected), ['bleeding', 'cardiac_arrest', 'choking']);
      for (const [incident, description] of Object.entries(expected)) {
        const result = renderResponses({view, t});
        assert.equal(result.buttons.length, 3);
        const button = result.buttons.find(el => el.props.children.includes(t[incident]));
        assert.equal(button.props.type, 'button');
        button.props.onClick();
        assert.deepEqual(result.updates.filter(([i]) => i === 0), [[0, description]]);
        assert.equal(result.focused, 1);
        assert.deepEqual(result.sent, []);
      }
    }

    for (const code of Object.keys(languages)) {
      const t = ui(code);
      for (const [protocol_id, node_id, yes, no] of [
        ['bleeding_adult_simple', 'object', t.noObject, t.embeddedObject],
        ['cardiac_arrest_adult_simple', 'response', t.unresponsive, t.responsive],
        ['cardiac_arrest_adult_simple', 'breathing', t.abnormalBreathing, t.normalBreathing],
        ['bleeding_adult_simple', 'breathing', t.yes, t.no],
      ]) {
        const record = {protocol_id, node_id, kind: 'question', language: code};
        const options = ['yes', 'no', 'unknown'];
        const {choices, sent} = renderResponses({view: {record, options}, t});
        assert.deepEqual(choices.map(btn => btn.props.children[0]), [yes, no, t.unknown]);
        for (const choice of choices) choice.props.onClick();
        assert.deepEqual(sent, options);
        for (const [pending, label] of Object.entries({yes, no})) {
          const observation = {...record, protocol_version: '0.2.1-demo', question: 'Test', answer: pending};
          const history = Recent({t, replies: [{action: 'message', text: 'Exercice'}, {action: 'confirm', observation}]});
          assert.equal(findElements(history, el => el.type === 'li').at(-1).props.children[0], label);
          const view = {record, pending, options: ['confirm', 'reject']};
          const result = renderResponses({view, t});
          assert.deepEqual(result.choices.map(btn => btn.props.children[0]), [t.confirm + ' « ' + label + ' »', t.reject]);
          assert.deepEqual(result.sent, []);
          result.choices[0].props.onClick();
          assert.deepEqual(result.sent, ['confirm']);
        }
      }
    }

    // Langue inconnue, brouillon déjà présent ou hors accueil : aucun bouton d'exemple.
    for (const args of [
      {view: {node: 'intake', options: ['message'], language: 'fr'}, t: ui('fr'), initialText: ' '},
      {view: {node: 'intake', options: ['message'], language: 'xx'}, t: ui('fr')},
      {view: {node: 'intake', options: ['message'], language: 'ar'}, t: ui('ar'), initialText: 'brouillon'},
      {view: {node: 'scene', options: ['message'], language: 'ar'}, t: ui('ar')},
    ]) {
      assert.equal(renderResponses(args).buttons.length, 0);
    }
  } finally {
    globalThis.React = previousReact;
  }
});

test('les trois observations mènent aux destinations prévues dans les neuf variantes de questions', async () => {
  const {readFileSync, readdirSync} = await import('node:fs');
  const {answerLabel} = await import('../public/i18n.js');
  const data = new URL('../../backend/data/', import.meta.url);
  const files = readdirSync(data).filter(name => /^protocol.*\.json$/.test(name));
  const books = files.map(file => JSON.parse(readFileSync(new URL(file, data), 'utf8')));
  for (const language of Object.keys(languages)) {
    const t = ui(language);
    for (const [protocol_id, node_id, positive, negative, next] of [
      ['bleeding_adult_simple', 'object', t.noObject, t.embeddedObject, 'pressure'],
      ['cardiac_arrest_adult_simple', 'response', t.unresponsive, t.responsive, 'breathing'],
      ['cardiac_arrest_adult_simple', 'breathing', t.abnormalBreathing, t.normalBreathing, 'cpr_start'],
    ]) {
      const book = books.find(b => b.id === protocol_id && b.language === language);
      const record = {protocol_id, node_id};
      for (const answer of ['yes', 'no']) {
        const observation = {...record, protocol_version: book.version, question: book.nodes[node_id].text, answer};
        assert.equal(observationLabel(observation, t), answerLabel(record, answer, t));
      }
      const destinations = ['yes', 'no', 'unknown'].map(action =>
        [answerLabel(record, action, t), book.nodes[node_id][action]]);
      assert.deepEqual(destinations, [[positive, next], [negative, 'refer'], [t.unknown, node_id]]);
    }
  }
});
