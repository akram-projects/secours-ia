import assert from 'node:assert/strict';
import test from 'node:test';
import {languages, ui} from '../public/i18n.js';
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
