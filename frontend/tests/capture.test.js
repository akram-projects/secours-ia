import assert from 'node:assert/strict';
import test from 'node:test';
import {setImmediate as settle} from 'node:timers/promises';
import {createCapture, transcribe} from '../public/capture.js';

function device({upload, permission, bytes = 3, detect} = {}) {
  const log = {stops: 0, starts: 0, status: [], uploads: [], drafts: []};
  const stream = {getTracks: () => [{stop() { log.stops++; }}]};
  globalThis.window = {isSecureContext: true, MediaRecorder: class {
    mimeType = 'audio/webm';
    state = 'inactive';
    start() { this.state = 'recording'; log.starts++; }
    stop() {
      this.state = 'inactive';
      this.ondataavailable?.({data: new Blob([new Uint8Array(bytes)])});
      queueMicrotask(() => this.onstop?.());
    }
  }};
  globalThis.document = {visibilityState: 'visible'};
  Object.defineProperty(navigator, 'mediaDevices', {configurable: true, value: {
    async getUserMedia(options) {
      assert.deepEqual(options, {audio: true});
      if (permission) await permission;
      return stream;
    },
  }});
  const capture = createCapture({
    detect,
    status: value => log.status.push(value),
    onText: text => log.drafts.push(text),
    upload(...args) {
      log.uploads.push(args);
      return upload ? upload(...args) : 'Réponse fictive';
    },
  });
  return {capture, log};
}

test('autorisation volontaire, libération du micro et brouillon sans envoi de tour', async () => {
  const {capture, log} = device();
  assert.equal(log.starts, 0);
  await capture.start('ary');
  await capture.start('ary');
  capture.stop();
  capture.stop();
  await settle();
  assert.equal(log.starts, 1);
  assert.equal(log.stops, 1);
  assert.deepEqual(log.status, ['requesting', 'recording', 'transcribing', 'review']);
  assert.equal(log.uploads.length, 1);
  assert.equal(log.uploads[0][0].type, 'audio/webm');
  assert.equal(log.uploads[0][1], 'ary');
  assert.deepEqual(log.drafts, ['Réponse fictive']);
});

test('fin de parole, silence et ancien détecteur après interruption', async () => {
  let finish, disposed = 0;
  const {capture, log} = device({
    detect(stream, onEnd) {
      finish = onEnd;
      return () => { disposed++; };
    },
  });
  await capture.start('fr', true);
  const stale = finish;
  capture.cancel();
  await capture.start('fr', true);
  stale('done');
  assert.equal(log.status.at(-1), 'recording');
  finish('silent');
  await settle();
  assert.equal(log.status.at(-1), 'noSpeech');
  assert.equal(log.uploads.length, 0);
  await capture.start('fr', true);
  finish('done');
  await settle();
  assert.equal(log.uploads.length, 1);
  assert.equal(disposed, 3);
  assert.equal(log.stops, 3);
});

test('refus, navigateur incompatible et arrière-plan sans envoi', async () => {
  const {capture, log} = device({permission: Promise.reject(new DOMException('', 'NotAllowedError'))});
  await capture.start('fr');
  assert.equal(log.status.at(-1), 'denied');
  window.isSecureContext = false;
  await capture.start('fr');
  assert.equal(log.status.at(-1), 'micError');
  document.visibilityState = 'hidden';
  window.isSecureContext = true;
  await capture.start('fr');
  assert.equal(log.starts, 0);
  assert.equal(log.uploads.length, 0);
});

test('annulation pendant la permission, la capture et la transcription', async () => {
  const grant = Promise.withResolvers();
  const first = device({permission: grant.promise});
  const pending = first.capture.start('fr');
  first.capture.cancel();
  grant.resolve();
  await pending;
  assert.equal(first.log.starts, 0);
  assert.equal(first.log.stops, 1);
  const second = device();
  await second.capture.start('fr');
  second.capture.cancel();
  await settle();
  assert.equal(second.log.stops, 1);
  assert.equal(second.log.uploads.length, 0);
  const reply = Promise.withResolvers();
  const third = device({upload: () => reply.promise});
  await third.capture.start('fr');
  third.capture.stop();
  await settle();
  third.capture.cancel();
  assert.equal(third.log.uploads[0][2].aborted, true);
  reply.resolve('Réponse périmée');
  await settle();
  assert.deepEqual(third.log.drafts, []);
});

test('son vide, trop volumineux, transcription vide, trop longue ou en panne', async () => {
  for (const [options, expected] of [
    [{bytes: 0}, 'noSpeech'], [{bytes: 6 * 1024 * 1024}, 'tooLong'],
    [{upload: () => ''}, 'noSpeech'], [{upload: () => 'x'.repeat(501)}, 'tooLong'],
    [{upload: () => Promise.reject(new Error())}, 'pendingService'],
  ]) {
    const {capture, log} = device(options);
    await capture.start('fr');
    capture.stop();
    await settle();
    assert.equal(log.status.at(-1), expected);
    assert.equal(log.stops, 1);
    if (options.bytes != null) assert.equal(log.uploads.length, 0);
    assert.deepEqual(log.drafts, []);
  }
});

test('passage en arrière-plan entre arrêt et envoi ou avant le retour du texte', async () => {
  const {capture, log} = device();
  await capture.start('fr');
  capture.stop();
  document.visibilityState = 'hidden';
  await settle();
  assert.equal(log.uploads.length, 0);
  const reply = Promise.withResolvers();
  const second = device({upload: () => reply.promise});
  await second.capture.start('fr');
  second.capture.stop();
  await settle();
  document.visibilityState = 'hidden';
  reply.resolve('Réponse tardive');
  await settle();
  assert.deepEqual(second.log.drafts, []);
});

test('adaptateur S3-03 · seuls le son et la langue sont transmis', async () => {
  const signal = new AbortController().signal;
  const blob = new Blob(['test'], {type: 'audio/mp4'});
  globalThis.fetch = async (url, options) => {
    assert.equal(url, '/api/transcriptions');
    assert.equal(options.method, 'POST');
    assert.equal(options.cache, 'no-store');
    assert.equal(options.signal, signal);
    assert.deepEqual([...options.body.keys()], ['audio', 'language']);
    assert.equal(options.body.get('language'), 'ar');
    assert.equal(options.body.get('audio').name, 'voice.mp4');
    return Response.json({text: '  مثال  '});
  };
  assert.equal(await transcribe(blob, 'ar', signal), 'مثال');
  for (const response of [new Response(null, {status: 503}), Response.json({text: 1})]) {
    globalThis.fetch = async () => response;
    await assert.rejects(transcribe(blob, 'ar', signal));
  }
});

test('arrêt automatique avant la limite de 20 secondes du serveur', async t => {
  t.mock.timers.enable({apis: ['setTimeout']});
  const {capture, log} = device();
  await capture.start('fr');
  t.mock.timers.tick(19499);
  assert.equal(log.stops, 0);
  t.mock.timers.tick(1);
  await settle();
  assert.equal(log.stops, 1);
  assert.equal(log.uploads.length, 1);
  assert.equal(log.status.at(-1), 'review');
});

test('erreurs HTTP de transcription sans brouillon ni affichage du détail serveur', async t => {
  let response;
  t.mock.method(globalThis, 'fetch', async () => response);
  for (const [status, code, expected] of [
    [422, 'empty_audio', 'noSpeech'],
    [413, 'audio_too_large', 'tooLong'],
    [413, 'audio_too_long', 'tooLong'],
    [413, null, 'tooLong'],
    [422, 'transcript_too_long', 'tooLong'],
    [422, 'invalid_audio', 'invalidAudio'],
    [415, 'unsupported_audio_format', 'invalidAudio'],
    [422, 'unknown', 'pendingService'],
    [503, 'transcriber_unavailable', 'pendingService'],
    [504, 'transcriber_timeout', 'pendingService'],
    [502, null, 'pendingService'],
  ]) {
    response = code ? Response.json({code, detail: 'Détail interne'}, {status}) :
      new Response('Erreur du proxy', {status});
    const {capture, log} = device({upload: transcribe});
    await capture.start('fr');
    capture.stop();
    await settle();
    assert.equal(log.status.at(-1), expected, code || String(status));
    assert.equal(log.stops, 1);
    assert.deepEqual(log.drafts, []);
  }
});
