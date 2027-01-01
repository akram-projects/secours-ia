import assert from 'node:assert/strict';
import {readdirSync, readFileSync, statSync} from 'node:fs';
import test from 'node:test';
import {recordings} from '../public/audio-manifest.js';
import {audioSource} from '../public/playback.js';

test('chaque enregistrement livré correspond à une fiche et à un fichier local non vide', () => {
  const data = new URL('../../backend/data/', import.meta.url);
  const protocols = readdirSync(data).filter(name => /^protocol.*\.json$/.test(name))
    .map(name => JSON.parse(readFileSync(new URL(name, data), 'utf8')));
  // Les langues peuvent être livrées séparément. Une fiche sans fichier reste en mode texte.
  const matched = new Set();
  for (const {id, version, language, nodes} of protocols) {
    for (const [node_id, {kind}] of Object.entries(nodes)) {
      const ref = {protocol_id: id, version, language, node_id, kind};
      const source = audioSource(ref);
      if (!source) continue;
      const file = statSync(new URL('../public' + source, import.meta.url));
      assert.ok(file.isFile() && file.size > 0, source);
      matched.add(JSON.stringify(ref));
    }
  }
  assert.equal(matched.size, recordings.length, 'Référence audio inconnue, ambiguë ou invalide');
});
