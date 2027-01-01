import assert from 'node:assert/strict';
import test from 'node:test';
import {examples, languages, ui} from '../public/i18n.js';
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

test('le bouton d’exemple suit la langue de session sans envoyer de tour', async () => {
  assert.deepEqual(examples, {
    fr: 'Un adulte saigne abondamment du bras',
    ar: 'نزيف شديد عند شخص بالغ',
    ary: 'واحد راشد كينزف بزاف',
  });
  const previousReact = globalThis.React;
  try {
    globalThis.React = {
      Fragment: Symbol('Fragment'),
      createElement: (type, props, ...children) => ({type, props: {...(props || {}), children}}),
    };
    const {Responses} = await import('../public/components.js');
    const renderResponses = ({view, t, initialText = ''}) => {
      const states = [initialText, ''];
      let stateIndex = 0;
      const updates = [];
      let focused = 0;
      let sent = 0;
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
        view, health: {classifier: 'fixture', transcription: false},
        mode: {active: false, microphoneDenied: {current: false}},
        send: () => { sent++; }, t,
      });
      const buttons = findElements(tree, el => el.type === 'button' && el.props.className === 'example');
      return {buttons, updates, get focused() { return focused; }, get sent() { return sent; }};
    };

    const cases = [
      [{node: 'intake', options: ['message'], language: 'fr'}, ui('ar'), examples.fr],
      [{node: 'intake', options: ['message'], language: 'ar'}, ui('fr'), examples.ar],
      [{node: 'intake', options: ['message'], language: 'ary'}, ui('ar'), examples.ary],
      [{node: 'intake', options: ['message']}, ui('ary'), examples.fr],
    ];
    for (const [view, t, expected] of cases) {
      const result = renderResponses({view, t});
      assert.equal(result.buttons.length, 1);
      assert.ok(result.buttons[0].props.children.includes(t.example));
      result.buttons[0].props.onClick();
      assert.deepEqual(result.updates.filter(([i]) => i === 0), [[0, expected]]);
      assert.equal(result.focused, 1);
      assert.equal(result.sent, 0);
    }

    // Langue inconnue, brouillon déjà présent ou hors accueil : aucun bouton d'exemple.
    for (const args of [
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
