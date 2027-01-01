import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import test from 'node:test';

test('la coque hors ligne contient les modules et laisse passer toutes les requêtes API', async () => {
  const listeners = {};
  const origin = 'https://example.test';
  let shell;
  globalThis.self = {
    location: {origin},
    addEventListener(name, listener) { listeners[name] = listener; },
    skipWaiting() {},
  };
  let cacheName;
  globalThis.caches = {open: async name => { cacheName = name; return {addAll(paths) { shell = paths; }}; }};
  await import('../public/sw.js');
  let install;
  listeners.install({waitUntil(promise) { install = promise; }});
  await install;
  assert.equal(cacheName, 'secours-shell-v12.1');
  for (const path of shell) {
    assert.ok(!path.startsWith('/api/'));
    assert.ok(existsSync(new URL('../public' + path, import.meta.url)), path);
  }
  for (const module of ['location', 'bilan', 'useSession', 'app', 'api', 'components', 'i18n', 'capture', 'voice',
    'audio-manifest', 'playback', 'speech']) {
    assert.ok(shell.includes('/' + module + '.js'));
  }
  for (const path of ['/api/health', '/api/sessions/test', '/api/sessions/test/location', '/api/sessions/test/bilan',
    '/api/transcriptions', '/audio/test.mp3']) {
    listeners.fetch({request: {url: origin + path, method: 'GET'}, respondWith: assert.fail});
  }
});
