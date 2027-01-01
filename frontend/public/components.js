import {useVoice, VoiceControls, VoiceStatus} from './voice.js';
import {priority} from './api.js';
import {answerLabel, examples, observationLabel} from './i18n.js';

const h = React.createElement;

const paths = {
  phone: 'M6 3h3l2 5-3 2a14 14 0 0 0 6 6l2-3 5 2v3a3 3 0 0 1-3 3A18 18 0 0 1 3 6a3 3 0 0 1 3-3Z',
  reset: 'M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6ZM14 3v6h6M9 14h6m-3-3v6',
  mic: 'M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0ZM5 10v1a7 7 0 0 0 14 0v-1M12 18v4M9 22h6',
  send: 'm3 3 18 9-18 9 3-9-3-9Zm3 9h15',
  change: 'M3 8h17l-4-4M21 16H4l4 4',
  example: 'M20 4H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h3v4l5-4h8a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2ZM7 9h10M7 13h6',
  arrow: 'M5 12h14m-6-6 6 6-6 6',
  pin: 'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  report: 'M9 5H6a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3M9 2h6v5H9zM8 12h8M8 16h6',
  expand: 'm6 9 6 6 6-6',
};

export function icon(name) {
  return h('svg', {width: 20, height: 20, viewBox: '0 0 24 24', fill: 'none',
    stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round',
    'aria-hidden': true}, h('path', {d: paths[name]}));
}

const answerOptions = ['yes', 'no', 'unknown', 'next', 'confirm', 'reject', 'resume'];

// Maroc · Allo SAMU · https://sehati.gov.ma/numeros_utiles
const SAMU = '141';

function Reset({busy, start, resetWarnings, stopVoice, t}) {
  const dialog = React.useRef(null);
  const [warnings, setWarnings] = React.useState([]);
  function requestReset() {
    const losses = resetWarnings();
    if (!losses.length) return start();
    // La boîte modale rend les commandes d'arrêt inaccessibles.
    if (losses.includes('stopVoice')) stopVoice();
    setWarnings(losses);
  }
  React.useLayoutEffect(() => {
    if (warnings.length) dialog.current.showModal();
  }, [warnings]);
  return h(React.Fragment, null,
    h('button', {className: 'reset', disabled: !!busy, onClick: requestReset, 'aria-label': t.newSession,
      title: t.newSession}, icon('reset'), h('span', null, t.newSession)),
    warnings.length > 0 && h('dialog', {ref: dialog, 'aria-labelledby': 'reset-title',
      'aria-describedby': 'reset-detail', onClose: () => setWarnings([])},
      h('h2', {id: 'reset-title'}, t.resetTitle),
      h('p', {id: 'reset-detail'}, warnings.map(key => t[key]).join(' ')),
      h('div', {className: 'tools'},
        h('button', {onClick: () => dialog.current.close()}, t.cancel),
        h('button', {className: 'primary', disabled: !!busy, onClick: () => {
          dialog.current.close();
          start();
        }}, t.resetConfirm))));
}

export function Header({view, busy, start, resetWarnings, stopVoice, send, pauseForCall, relayPending, t}) {
  const lastClick = React.useRef(-Infinity);
  function dial(event) {
    const now = performance.now();
    if (event.detail > 1 || now - lastClick.current < 1000) return;
    lastClick.current = now;
    // Masquer la fiche avant de quitter la page, sans attendre le réseau.
    ReactDOM.flushSync(pauseForCall);
    const link = document.createElement('a');
    link.href = 'tel:' + SAMU;
    try {
      link.click();
    } catch {
      // Certains navigateurs refusent tel: sans signaler l'échec. Afficher
      // dans tous les cas la possibilité de composer le numéro manuellement.
    }
  }
  const change = view?.options.includes('change') && (view.revision > 0 || busy);
  const relay = view && !view.paused && handoverChoices(view, busy).length > 0;
  function showRelay() {
    const panel = document.getElementById('handover');
    panel.focus({preventScroll: true});
    panel.scrollIntoView({block: 'start'});
  }
  return h('header', null, h('div', {className: 'toolbar'},
    h('div', {className: 'brand', dir: 'ltr'}, h('img', {src: '/icon.svg', alt: '', width: 36, height: 36}),
      h('span', null, 'Secours', h('span', {className: 'accent'}, 'IA')),
      h('small', {className: 'demo'}, t.demo)),
    view && h(Reset, {busy, start, resetWarnings, stopVoice, t}),
    h('button', {className: 'call', onClick: dial,
      'aria-label': t.dial,
      'aria-description': t.dialHint},
      icon('phone'), h('span', null, 'SAMU ' + SAMU, h('small', null, t.realNumber))),
    (change || relay) && h('div', {className: 'interrupts'},
      change && h('button', {className: 'change', disabled: busy === 'change' || relayPending,
        onClick: () => send('change')}, icon('change'), t.change),
      relay && h('button', {className: 'relay-link', 'aria-controls': 'handover', onClick: showRelay},
        change ? t.relayShort : t.relay, icon('expand')))));
}

export function DialerHelp({t}) {
  return h('p', {className: 'dialer-help'}, t.dialHelp);
}

export function Footer({record, t}) {
  return h('footer', null,
    h('p', null, t.unvalidated),
    h('details', null, h('summary', null, t.about),
      h('p', null, t.aboutDemo),
      h('p', null, t.morocco + ' · SAMU ' + SAMU + ' · ',
        h('a', {href: 'https://sehati.gov.ma/numeros_utiles', target: '_blank', rel: 'noreferrer'}, t.source)),
      record && h('p', {className: 'reference'},
        t.protocol + ' ' + record.protocol_id + ' · ' + t.version + ' ' + record.version + ' · ' + t.step + ' ' + record.node_id)));
}

export function Current({view, synced, replies, t}) {
  const {record, notice, pending, error} = view;
  const welcome = view.revision === 0;
  const last = replies.at(-1);
  return h('div', {className: 'current' + (welcome ? ' welcome' : '')},
    welcome && h('img', {className: 'kit', src: '/kit.svg', alt: '', width: 238, height: 144}),
    last?.text && !pending && h('p', {className: 'reply'}, h('span', {className: 'sr-only'}, t.you + ' · '), h('bdi', null, last.text)),
    synced && h('p', {className: 'notice'}, t.synced),
    (record?.contact || record?.kind === 'instruction') && h('p', {className: 'notice'},
      h('strong', null, t.simulationOnly), record.contact && ' · ' + t.demoHelp),
    record?.contact && h('p', {className: 'contact', dir: 'auto', lang: record.language},
      icon('phone'), record.contact),
    welcome && h('h1', null, t.welcome),
    notice && !pending && h(welcome || record ? 'p' : 'h1', {className: error ? 'error' : 'notice', dir: 'auto'}, t.translate(notice)),
    record && h('h1', {className: 'instruction', lang: record.language, dir: 'auto'}, record.text));
}

const handover = ['operator', 'on_site', 'close'];

// Une pause en attente réseau peut encore être interrompue par un relais.
function handoverChoices(view, busy) {
  if (busy === 'start') return [];
  return handover.filter(action => view.options.includes(action) && priority[action] > (priority[busy] || 0));
}

export function Handover({view, send, busy, t}) {
  const [closing, setClosing] = React.useState(false);
  const choices = handoverChoices(view, busy);
  if (!choices.length) return null;
  return h('section', {id: 'handover', className: 'handover', tabIndex: -1, 'aria-label': t.relay},
    h('p', null, t.relayOptions),
    h('div', {className: 'tools'},
      choices.map(action => h('button', {key: action, onClick: () => {
        if (action === 'close' && !closing) setClosing(true);
        else send(action);
      }}, action === 'close' && closing ? t.closeConfirm : t[action])),
      closing && h('button', {onClick: () => setClosing(false)}, t.closeCancel)));
}

export function Gesture({declareGesture, view, writing, onWriting, t}) {
  const [status, setStatus] = React.useState('');
  async function confirm() {
    onWriting(true);
    try {
      await declareGesture(view.record);
      setStatus('saved');
    } catch {
      // Ne jamais rejouer une déclaration en cas de réponse perdue.
      setStatus('uncertain');
    } finally {
      onWriting(false);
    }
  }
  return h('div', {className: 'gesture'},
    status === 'saved' ? h('p', {role: 'status'}, t.gestureSaved) :
    status === 'uncertain' ? h('p', {role: 'alert'}, t.gestureUncertain) :
    h('div', {className: 'tools'}, status === 'confirm' ? h(React.Fragment, null,
      h('button', {disabled: writing, onClick: confirm}, t.gestureConfirm),
      h('button', {disabled: writing, onClick: () => setStatus('')}, t.gestureCancel)) :
      h('button', {disabled: writing, onClick: () => setStatus('confirm')}, t.gesture)));
}

export function Responses({view, health, send, t, mode, setActivity}) {
  const [text, setText] = React.useState('');
  const field = React.useRef(null);
  const voice = useVoice({view, health, t, setText, field, mode});
  React.useLayoutEffect(() => {
    setActivity('draft', !!text);
    setActivity('voice', mode.active || voice.capturing || voice.status === 'playing');
    return () => {
      setActivity('draft', false);
      setActivity('voice', false);
    };
  }, [text, voice.status, voice.capturing, mode.active, setActivity]);
  function edit(value) {
    voice.cancel();
    setText(value);
  }
  const actions = view.options.filter(action => answerOptions.includes(action) || (view.paused && handover.includes(action)));
  const reportOnly = view.pending || view.record?.kind === 'instruction';
  const intake = view.node === 'intake';
  const sessionLanguage = view.language || 'fr';
  const samples = Object.hasOwn(examples, sessionLanguage) ? examples[sessionLanguage] : null;
  const message = text.trim();
  function submit(event) {
    event.preventDefault();
    if (message) send('message', message);
  }

  return h(React.Fragment, null,
    actions.length > 0 && h('div', {className: 'actions'},
      actions.map(action => h('button', {
        key: action, disabled: !!message, onClick: () => send(action),
        className: ['resume', 'confirm', 'next'].includes(action) ? 'primary'
          : ['yes', 'no'].includes(action) ? 'direct' : '',
      }, action === 'confirm' ? t.confirm + ' « ' + answerLabel(view.record, view.pending, t) + ' »'
        : answerLabel(view.record, action, t),
      action === 'next' && icon('arrow')))),
    view.options.includes('message') && h('form', {onSubmit: submit},
      h(VoiceStatus, {voice, t}),
      reportOnly && h('p', {id: 'hint'}, t.interrupts),
      h('div', {className: 'composer'},
        h('textarea', {
          ref: field, 'aria-label': t.message, 'aria-describedby': reportOnly ? 'hint privacy' : 'privacy',
          value: text, dir: 'auto', maxLength: 500, autoComplete: 'off', rows: 1,
          placeholder: intake ? t.describe : reportOnly ? t.reportChange : t.answer,
          onChange: e => edit(e.target.value),
          onKeyDown: e => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
          },
        }),
        !text && voice.enabled && !voice.capturing
          ? h('button', {key: 'mic', type: 'button', className: 'dictate', onClick: voice.start,
              'aria-describedby': 'mic-privacy'}, icon('mic'), t.mic)
          : h('button', {key: 'send', className: 'primary', type: 'submit', disabled: !message},
              t.send, icon('send'))),
      h('div', {className: 'form-note'},
        h('small', {id: 'privacy'}, health?.classifier === 'groq' && t.cloud + ' ',
          t.privacy),
        text.length >= 450 && h('small', null, text.length + ' / 500')),
      h(VoiceControls, {voice, t, intake}),
      intake && !text && samples && h('details', {className: 'examples'},
        h('summary', null, icon('example'), t.example, icon('expand')),
        Object.entries(samples).map(([incident, sample]) =>
          h('button', {key: incident, type: 'button', className: 'example',
            onClick: () => { edit(sample); field.current.focus(); }}, t[incident])))));
}

export function Recent({replies, t}) {
  if (replies.length < 2) return null;
  return h('details', {className: 'recent'}, h('summary', null, t.history),
    h('ol', null, replies.map(({action, text, observation}, i) => h('li', {key: i, dir: 'auto'},
      observation ? observationLabel(observation, t) : text || t[action]))));
}
