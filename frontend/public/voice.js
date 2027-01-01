import {createCapture} from './capture.js';
import {createPlayer, audioSource} from './playback.js';
import {recordings} from './audio-manifest.js';

function onBackground(cancel) {
  const visibility = () => { if (document.visibilityState !== 'visible') cancel(); };
  window.addEventListener('pagehide', cancel);
  document.addEventListener('visibilitychange', visibility);
  return () => {
    window.removeEventListener('pagehide', cancel);
    document.removeEventListener('visibilitychange', visibility);
  };
}

// Le choix survit aux tours ordinaires, jamais à un changement de session,
// à une restauration, à une interruption ou à un passage en arrière-plan.
export function useVoiceMode({view, busy, error, restored, t}) {
  const [choice, setChoice] = React.useState(null);
  const microphoneDenied = React.useRef(false);
  const interrupted = !view || view.paused || view.error || error ||
    ['start', 'change', 'pause', 'operator', 'on_site', 'close', 'resume'].includes(busy);
  const active = !!choice && !interrupted && choice.restored === restored && choice.t === t;
  React.useLayoutEffect(() => {
    if (choice && !active) setChoice(null);
  }, [choice, active]);
  React.useLayoutEffect(() => onBackground(() => setChoice(null)), []);
  return {active, microphoneDenied, toggle: () => setChoice(active ? null : {restored, t})};
}

// Un contrôleur par fiche. Ni la révision ni les données de session ne sont
// envoyées avec l'audio. Les anciens callbacks perdent toute autorité à l'arrêt.
export function createVoice({
  view, enabled, automatic, microphoneDenied, status, onText, hasDraft, catalog = recordings,
}) {
  const {record, pending, language = 'fr'} = view;
  const source = record?.language === language ? audioSource(record, catalog) : null;
  const hasRecordings = catalog.some(item => item.language === language);
  const player = createPlayer(status);
  const capture = createCapture({
    status(value) {
      if (value === 'denied') microphoneDenied.current = true;
      status(value);
    },
    onText,
  });
  const canRespond = !view.paused && view.options.includes('message');
  const canListen = () => canRespond && enabled && !hasDraft() && document.visibilityState === 'visible';

  function listen(manual = false) {
    if (!canListen() || (!manual && microphoneDenied.current)) return;
    player.stop();
    if (manual) microphoneDenied.current = false;
    capture.start(language, automatic);
  }

  function read() {
    if (!canRespond || !record) return;
    capture.cancel();
    player.play(source, () => {
      if (automatic && !pending && record.kind === 'question') listen();
    });
  }

  function begin() {
    if (!automatic || pending || hasDraft() || view.error || !canRespond) return;
    if (record) read();
    else if (view.node === 'intake') listen();
  }

  function cancel() {
    player.stop();
    capture.cancel();
  }
  return {begin, cancel, read, source, hasRecordings, enabled, start: () => listen(true), stop: capture.stop};
}

// Responses est remonté à chaque révision. Le nettoyage synchrone précède
// notamment l'ouverture du composeur par ReactDOM.flushSync.
export function useVoice({view, health, t, setText, field, mode}) {
  const [status, setStatus] = React.useState('');
  const enabled = health?.transcription === true;
  const controller = React.useMemo(() => createVoice({
    view, enabled, automatic: mode.active, microphoneDenied: mode.microphoneDenied,
    status: setStatus,
    hasDraft: () => !!field.current?.value,
    onText(text) {
      setText(text);
      field.current?.focus();
    },
  }), [view, enabled, mode.active, mode.microphoneDenied, field, setText]);
  React.useLayoutEffect(() => {
    const remove = onBackground(controller.cancel);
    controller.begin();
    return () => {
      remove();
      controller.cancel();
    };
  }, [controller, t]);
  const capturing = ['requesting', 'recording', 'transcribing'].includes(status);
  return {...controller, status, mode, capturing};
}

export function VoiceStatus({voice, t}) {
  const h = React.createElement;
  const {status, stop, cancel, capturing} = voice;
  const panel = React.useRef(null);
  React.useLayoutEffect(() => {
    if (capturing || status === 'playing') panel.current.scrollIntoView({block: 'nearest'});
  }, [capturing, status]);
  return h('div', {ref: panel, className: 'voice-status'},
    h('p', {role: 'status'}, status && t[status]),
    status === 'playing' && h('button', {type: 'button', onClick: cancel}, t.stopPlaying),
    status === 'recording' && h('button', {type: 'button', className: 'primary', onClick: stop}, t.stop),
    capturing && h('button', {type: 'button', onClick: cancel}, t.cancelMic));
}

export function VoiceControls({voice, t, draft}) {
  const h = React.createElement;
  const {status, enabled, start, capturing, read, source, hasRecordings, mode} = voice;
  const playing = status === 'playing';
  const available = enabled || hasRecordings;
  const hint = mode.microphoneDenied.current ? t.manualMic : t.voiceHint;
  return h('div', {className: 'voice'},
    h('div', {className: 'tools'},
      h('button', {type: 'button', disabled: !available, 'aria-pressed': mode.active,
        'aria-describedby': 'voice-hint', onClick: mode.toggle}, mode.active ? t.voiceOff : t.voiceOn),
      source && !playing && h('button', {type: 'button', onClick: read}, t.replay),
      !capturing && h('button', {type: 'button', disabled: !enabled || draft, onClick: start,
        'aria-describedby': 'voice-hint'}, t.mic)),
    h('small', {id: 'voice-hint'},
      enabled ? hint + ' ' + t.micPrivacy : t.pendingService,
      !hasRecordings && ' ' + t.waitingAudio));
}
