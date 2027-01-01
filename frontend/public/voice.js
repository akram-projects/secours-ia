import {createCapture} from './capture.js';

// Responses est remonté à chaque révision et retiré dès une interruption.
// Le nettoyage synchrone précède notamment l'ouverture du composeur.
export function useVoice({view, health, t, setText, field}) {
  const [status, setStatus] = React.useState('');
  const [capture] = React.useState(() => createCapture({
    status: setStatus,
    onText(text) {
      setText(text);
      field.current?.focus();
    },
  }));
  React.useLayoutEffect(() => {
    const cancel = () => capture.cancel();
    const visibility = () => { if (document.visibilityState !== 'visible') cancel(); };
    window.addEventListener('pagehide', cancel);
    document.addEventListener('visibilitychange', visibility);
    return () => {
      window.removeEventListener('pagehide', cancel);
      document.removeEventListener('visibilitychange', visibility);
      cancel();
    };
  }, [capture, t, view.language]);
  return {
    status,
    enabled: health?.transcription === true,
    start: () => capture.start(view.language || 'fr'),
    stop: capture.stop,
    cancel: () => capture.cancel(),
  };
}

export function VoiceControls({voice, t, draft}) {
  const h = React.createElement;
  const {status, enabled, start, stop, cancel} = voice;
  const active = ['requesting', 'recording', 'transcribing'].includes(status);
  return h('div', {className: 'voice'},
    h('div', {className: 'tools'},
      !active && h('button', {type: 'button', disabled: !enabled || draft, onClick: start,
        'aria-describedby': 'voice-hint'}, t.mic),
      status === 'recording' && h('button', {type: 'button', className: 'primary', onClick: stop}, t.stop),
      active && h('button', {type: 'button', onClick: cancel}, t.cancelMic)),
    h('small', {id: 'voice-hint'}, enabled ? t.micPrivacy : t.pendingService),
    h('p', {role: 'status'}, status && t[status]));
}
