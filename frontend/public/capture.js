import {watchSpeech} from './speech.js';

const transcriptionErrors = new Map([
  ['empty_audio', 'noSpeech'],
  ['audio_too_large', 'tooLong'],
  ['audio_too_long', 'tooLong'],
  ['transcript_too_long', 'tooLong'],
  ['invalid_audio', 'invalidAudio'],
  ['unsupported_audio_format', 'invalidAudio'],
]);

// Seuls le son et la langue du parcours sont transmis à S3-03.
export async function transcribe(audio, language, signal) {
  const form = new FormData();
  const extension = audio.type.includes('mp4') ? 'mp4' : audio.type.includes('ogg') ? 'ogg' : 'webm';
  form.append('audio', audio, 'voice.' + extension);
  form.append('language', language);
  const response = await fetch('/api/transcriptions', {
    method: 'POST', body: form, cache: 'no-store', signal, redirect: 'error',
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    const error = new Error('Transcription indisponible');
    error.code = problem?.code ?? (response.status === 413 ? 'audio_too_large' : null);
    throw error;
  }
  const data = await response.json();
  if (typeof data.text !== 'string') throw new Error('Transcription invalide');
  return data.text.trim();
}

const maxBytes = 5 * 1024 * 1024;
// Laisser une marge pour l’arrêt de MediaRecorder avant les 20 s du serveur.
const maxDuration = 19500;

function releaseInput(job) {
  clearTimeout(job.timer);
  job.unwatch?.();
  job.unwatch = null;
  job.stream?.getTracks().forEach(track => track.stop());
  job.stream = null;
}

function release(job) {
  if (job.recorder) {
    const recorder = job.recorder;
    recorder.onstop = recorder.onerror = recorder.ondataavailable = null;
    if (recorder.state !== 'inactive') {
      try { recorder.stop(); } catch { /* libérer aussi les pistes */ }
    }
  }
  releaseInput(job);
  job.chunks.length = 0;
}

// Une tentative est propriétaire de ses pistes, de sa minuterie et de son envoi.
// Une autorisation tardive ne doit jamais réactiver le micro.
export function createCapture({status, onText, upload = transcribe, detect = watchSpeech}) {
  let current = null;

  function cancel(next = '') {
    const job = current;
    current = null;
    if (job) {
      release(job);
      job.controller.abort();
    }
    status(next);
  }

  async function submit(job) {
    if (job !== current) return;
    if (document.visibilityState !== 'visible') return cancel();
    const audio = new Blob(job.chunks, {type: job.recorder.mimeType || job.chunks[0]?.type});
    release(job);
    if (!audio.size) return cancel('noSpeech');
    if (audio.size > maxBytes) return cancel('tooLong');
    status('transcribing');
    job.timer = setTimeout(() => cancel('pendingService'), 20000);
    try {
      const text = await upload(audio, job.language, job.controller.signal);
      if (job !== current) return;
      if (document.visibilityState !== 'visible') return cancel();
      if (!text) return cancel('noSpeech');
      if (text.length > 500) return cancel('tooLong');
      clearTimeout(job.timer);
      current = null;
      status('review');
      onText(text);
    } catch (error) {
      if (job !== current) return;
      if (document.visibilityState !== 'visible') return cancel();
      cancel(transcriptionErrors.get(error?.code) || 'pendingService');
    }
  }

  function stop() {
    const job = current;
    if (job?.recorder?.state !== 'recording') return;
    try {
      job.recorder.stop();
      releaseInput(job);
    } catch {
      cancel('micError');
    }
  }

  async function start(language, automatic = false) {
    if (current || document.visibilityState !== 'visible') return;
    const Recorder = window.MediaRecorder;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !Recorder) {
      return cancel('micError');
    }
    const job = {language, chunks: [], controller: new AbortController()};
    current = job;
    status('requesting');
    job.timer = setTimeout(() => cancel('micError'), 30000);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({audio: true});
      if (job !== current) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      job.stream = stream;
      if (document.visibilityState !== 'visible') return cancel();
      clearTimeout(job.timer);
      const recorder = job.recorder = new Recorder(stream);
      recorder.ondataavailable = ({data}) => {
        if (job === current && data.size) job.chunks.push(data);
      };
      recorder.onstop = () => submit(job);
      recorder.onerror = () => { if (job === current) cancel('micError'); };
      recorder.start();
      status('recording');
      job.timer = setTimeout(stop, maxDuration);
      if (automatic) {
        job.unwatch = detect(stream, result => {
          if (job !== current || recorder.state !== 'recording') return;
          if (result === 'silent') cancel('noSpeech');
          else stop();
        });
      }
    } catch (error) {
      if (job === current) cancel(error.name === 'NotAllowedError' ? 'denied' : 'micError');
    }
  }

  return {start, stop, cancel};
}
