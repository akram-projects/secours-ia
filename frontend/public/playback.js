import {recordings} from './audio-manifest.js';

export function audioSource(record, catalog = recordings) {
  if (!record || !['question', 'instruction'].includes(record.kind)) return null;
  const keys = ['protocol_id', 'version', 'language', 'node_id'];
  const matches = catalog.filter(item => keys.every(key => record[key] && item[key] === record[key]));
  if (matches.length !== 1) return null;
  const file = matches[0].file;
  // Chemin local sous /audio, sans traversée de répertoire, URL externe ni paramètres.
  if (typeof file !== 'string' ||
      !/^(?:[\w.-]+\/)*[\w.-]+\.(?:mp3|ogg|wav|m4a|webm)$/i.test(file) ||
      file.split('/').some(segment => segment.startsWith('.'))) return null;
  return '/audio/' + file;
}

export function createPlayer(status) {
  let current = null;

  function stop() {
    const job = current;
    if (!job) return;
    current = null;
    clearTimeout(job.timer);
    const audio = job.audio;
    audio.onended = audio.onerror = audio.onplaying = null;
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    status('');
  }

  function play(source, finished) {
    stop();
    if (document.visibilityState !== 'visible') return;
    if (!source || !window.Audio) return status('audioError');
    const job = {};
    function fail() {
      if (current !== job) return;
      stop();
      status('audioError');
    }
    try {
      const audio = job.audio = new window.Audio();
      current = job;
      audio.onended = () => {
        if (current !== job) return;
        stop();
        if (document.visibilityState === 'visible') finished();
      };
      audio.onerror = fail;
      audio.onplaying = () => clearTimeout(job.timer);
      job.timer = setTimeout(fail, 10000);
      status('playing');
      audio.src = source;
      Promise.resolve(audio.play()).catch(fail);
    } catch {
      if (current === job) fail();
      else status('audioError');
    }
  }

  return {play, stop};
}
