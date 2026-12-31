const h = React.createElement;

const paths = {
  phone: 'M6 3h3l2 5-3 2a14 14 0 0 0 6 6l2-3 5 2v3a3 3 0 0 1-3 3A18 18 0 0 1 3 6a3 3 0 0 1 3-3Z',
  reset: 'M3 4v6h6 M3.5 10a8.5 8.5 0 1 1 1.4 7',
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

const labels = {
  yes: 'Oui', no: 'Non', unknown: 'Je ne sais pas', next: 'Suite',
  confirm: 'Confirmer', reject: 'Corriger', resume: 'Reprendre sans guidage professionnel',
  operator: 'Un opérateur me guide', on_site: 'Les secours sont sur place', close: 'Terminer',
};

// Maroc · Allo SAMU · https://sehati.gov.ma/numeros_utiles
const SAMU = '141';

export function Header({view, busy, start, send, pauseForCall, relayPending}) {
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
  return h('header', null, h('div', {className: 'toolbar'},
    h('div', {className: 'brand'}, h('img', {src: '/icon.svg', alt: '', width: 36, height: 36}),
      h('span', null, 'Secours', h('span', {className: 'accent'}, 'IA')),
      h('small', {className: 'demo'}, 'Démo')),
    view && h('button', {className: 'reset', disabled: !!busy, onClick: start, 'aria-label': 'Nouvelle session',
      title: 'Nouvelle session'}, icon('reset'), h('span', null, 'Nouvelle session')),
    change && h('button', {className: 'change', disabled: busy === 'change' || relayPending,
      onClick: () => send('change')}, icon('change'), 'La situation a changé'),
    h('button', {className: 'call', onClick: dial,
      'aria-label': 'SAMU ' + SAMU + ' (Maroc) · Ouvrir le composeur',
      'aria-description': 'Numéro réel. Suspend le guidage et ouvre le composeur. À réserver aux urgences.'},
      icon('phone'), h('span', null, 'SAMU ' + SAMU, h('small', null, 'Maroc · N° réel')))));
}

export function DialerHelp() {
  return h('p', {className: 'dialer-help'}, 'Si le composeur ne s’ouvre pas, composez le ' +
    SAMU + ' sur un téléphone (SAMU Maroc). N’appelez pas pour un exercice.');
}

export function Footer({record}) {
  return h('footer', null,
    h('p', null, 'Consignes non validées médicalement.'),
    h('details', null, h('summary', null, 'À propos de SecoursIA'),
      h('p', null, 'Exercice de premiers secours sur adulte. Le bouton SAMU ouvre le composeur avec un numéro réel. Vous décidez de lancer l’appel.'),
      h('p', null, 'Maroc · SAMU ' + SAMU + ' · ',
        h('a', {href: 'https://sehati.gov.ma/numeros_utiles', target: '_blank', rel: 'noreferrer'}, 'Source officielle Sehati')),
      record && h('p', {className: 'reference'},
        'Protocole ' + record.protocol_id + ' · Version ' + record.version + ' · Étape ' + record.node_id)));
}

export function Current({view, synced, replies}) {
  const {record, notice, pending, error} = view;
  const welcome = view.revision === 0;
  const last = replies.at(-1);
  return h('div', {className: 'current' + (welcome ? ' welcome' : '')},
    welcome && h('img', {className: 'kit', src: '/kit.svg', alt: '', width: 238, height: 144}),
    last?.text && !pending && h('p', {className: 'reply'}, h('span', {className: 'sr-only'}, 'Vous · '), last.text),
    synced && h('p', {className: 'notice'}, 'Session synchronisée. Vérifiez l’étape affichée avant de répondre.'),
    record?.contact && h('div', null,
      h('p', {className: 'contact'}, icon('phone'), record.contact),
      h('small', {className: 'notice'}, 'Pour cet exercice, utilisez les choix de relais ci-dessous. Le bouton SAMU ouvre un numéro réel.')),
    welcome && h('h1', null, 'Que se passe-t-il ?'),
    notice && !pending && h(welcome || record ? 'p' : 'h1', {className: error ? 'error' : 'notice'}, notice),
    record && h('h1', {className: 'instruction'}, record.text));
}

const example = 'Un adulte saigne abondamment du bras';

const handover = ['operator', 'on_site', 'close'];

// Reste utilisable quand une réponse est en cours ou qu'un brouillon est saisi.
export function Handover({view, send, relayPending}) {
  const [closing, setClosing] = React.useState(false);
  const choices = handover.filter(action => view.options.includes(action));
  if (!choices.length || relayPending) return null;
  return h('section', {className: 'handover', 'aria-label': 'Relais professionnel'},
    h('p', null, 'Relais professionnel ou fin de l’assistance'),
    h('div', {className: 'tools'},
      choices.map(action => h('button', {key: action, onClick: () => {
        if (action === 'close' && !closing) setClosing(true);
        else send(action);
      }}, action === 'close' && closing ? 'Confirmer la clôture' : labels[action])),
      closing && h('button', {onClick: () => setClosing(false)}, 'Annuler la clôture')));
}

export function Gesture({declareGesture, view, writing, onWriting}) {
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
    status === 'saved' ? h('p', {role: 'status'}, 'Geste déclaré dans le bilan.') :
    status === 'uncertain' ? h('p', {role: 'alert'}, 'Enregistrement non confirmé. Vérifiez le bilan.') :
    h('div', {className: 'tools'}, status === 'confirm' ? h(React.Fragment, null,
      h('button', {disabled: writing, onClick: confirm}, 'Je confirme avoir effectué ce geste'),
      h('button', {disabled: writing, onClick: () => setStatus('')}, 'Annuler la déclaration')) :
      h('button', {disabled: writing, onClick: () => setStatus('confirm')}, 'Déclarer ce geste dans le bilan')));
}

export function Responses({view, health, send}) {
  const [text, setText] = React.useState('');
  const field = React.useRef(null);
  const actions = view.options.filter(action => labels[action] && (view.paused || !handover.includes(action)));
  const reportOnly = view.pending || view.record?.kind === 'instruction';
  const intake = view.node === 'intake';
  const message = text.trim();
  function submit(event) {
    event.preventDefault();
    if (message) send('message', message);
  }

  return h(React.Fragment, null,
    actions.length > 0 && h('div', {className: 'actions'},
      actions.map(action => h('button', {
        key: action, disabled: !!message, onClick: () => send(action),
        className: ['resume', 'confirm', 'next'].includes(action) ? 'primary' : '',
      }, action === 'confirm' ? 'Confirmer « ' + labels[view.pending] + ' »' : labels[action],
      action === 'next' && icon('arrow')))),
    view.options.includes('message') && h('form', {onSubmit: submit},
      reportOnly && h('p', {id: 'hint'}, 'Un nouveau message interrompt cette étape.'),
      h('div', {className: 'composer'},
        h('textarea', {
          ref: field, 'aria-label': 'Message', 'aria-describedby': reportOnly ? 'hint privacy' : 'privacy',
          value: text, maxLength: 500, autoComplete: 'off', rows: 1,
          placeholder: intake ? 'Décrivez la situation…' : reportOnly ? 'Signaler un changement…' : 'Votre réponse…',
          onChange: e => setText(e.target.value),
          onKeyDown: e => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
          },
        }),
        h('button', {className: 'primary', type: 'submit', 'aria-label': 'Envoyer', disabled: !message},
          h('span', null, 'Envoyer'), icon('send'))),
      h('div', {className: 'form-note'},
        h('small', {id: 'privacy'}, health?.classifier === 'groq' && 'Vos messages sont envoyés à Groq. ',
          'Ne saisissez aucune donnée personnelle.'),
        text.length >= 450 && h('small', null, text.length + ' / 500')),
      intake && !message && h('button', {type: 'button', className: 'example',
        onClick: () => { setText(example); field.current.focus(); }},
        icon('example'), 'Essayer un exemple')));
}

export function Recent({replies}) {
  if (replies.length < 2) return null;
  return h('details', {className: 'recent'}, h('summary', null, 'Réponses précédentes'),
    h('ol', null, replies.map((reply, i) => h('li', {key: i}, reply.text || labels[reply.action]))));
}
