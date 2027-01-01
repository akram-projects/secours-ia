import assert from 'node:assert/strict';
import {readdirSync, readFileSync, statSync} from 'node:fs';
import test from 'node:test';
import {recordings} from '../public/audio-manifest.js';
import {audioSource} from '../public/playback.js';

test('chaque question et consigne a exactement son MP3 local dans la bonne version', () => {
  const data = new URL('../../backend/data/', import.meta.url);
  const protocols = readdirSync(data).filter(name => /^protocol.*\.json$/.test(name))
    .map(name => JSON.parse(readFileSync(new URL(name, data), 'utf8')));
  const expected = [];
  for (const {id, version, language, nodes} of protocols) {
    for (const [node_id, {kind}] of Object.entries(nodes)) {
      if (!['question', 'instruction'].includes(kind)) continue;
      const ref = {protocol_id: id, version, language, node_id, kind};
      const file = language + '/' + id + '-' + version + '/' + node_id + '.mp3';
      assert.equal(audioSource(ref), '/audio/' + file, file);
      const stat = statSync(new URL('../public/audio/' + file, import.meta.url));
      assert.ok(stat.isFile() && stat.size > 0, file);
      expected.push(file);
    }
  }
  assert.equal(recordings.length, expected.length, 'Référence superflue dans le manifeste');
  const files = readdirSync(new URL('../public/audio/', import.meta.url), {recursive: true})
    .filter(name => name.endsWith('.mp3')).map(name => name.replaceAll('\\', '/'));
  assert.deepEqual(files.sort(), expected.sort());
});
