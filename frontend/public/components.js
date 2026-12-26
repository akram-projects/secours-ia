const h = React.createElement;

const paths = {
  phone: 'M6 3h3l2 5-3 2a14 14 0 0 0 6 6l2-3 5 2v3a3 3 0 0 1-3 3A18 18 0 0 1 3 6a3 3 0 0 1 3-3Z',
  reset: 'M3 4v6h6 M3.5 10a8.5 8.5 0 1 1 1.4 7',
  send: 'm3 3 18 9-18 9 3-9-3-9Zm3 9h15',
  change: 'M3 8h17l-4-4M21 16H4l4 4',
  shield: 'm12 2 8 3v6q0 7-8 11-8-4-8-11V5l8-3Zm0 6v4m0 4v.1',
  example: 'M20 4H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h3v4l5-4h8a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2ZM7 9h10M7 13h6',
  arrow: 'M5 12h14m-6-6 6 6-6 6',
};

export function icon(name) {
  return h('svg', {width: 20, height: 20, viewBox: '0 0 24 24', fill: 'none',
    stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round',
    'aria-hidden': true}, h('path', {d: paths[name]}));
}

const labels = {
  yes: 'Oui', no: 'Non', unknown: 'Je ne sais pas', next: 'Suite',
  confirm: 'Confirmer', reject: 'Corriger', resume: 'Reprendre sans guidage professionnel',
};

export function Header({view, busy, start, send}) {
  const change = view?.options.includes('change') && (view.revision > 0 || busy);
  return h('header', null, h('div', {className: 'toolbar'},
    h('div', {className: 'brand'}, h('img', {src: '/icon.svg', alt: '', width: 36, height: 36}),
      'Secours', h('span', null, 'IA')),
    h('button', {className: 'reset', disabled: !!busy, onClick: start, 'aria-label': 'Nouvelle session',
      title: 'Nouvelle session'}, icon('reset'), h('span', null, 'Nouvelle session')),
    change && h('button', {className: 'change', disabled: ['change', 'pause'].includes(busy),
      onClick: () => send('change')}, icon('change'), 'La situation a changé'),
    h('button', {className: 'call', disabled: !view?.options.includes('pause') || busy === 'pause',
      onClick: () => send('pause'), 'aria-description': 'Suspend le guidage. Aucun appel réel.'},
      icon('phone'), 'Simuler l’appel')));
}

export function Warning({cloud, welcome}) {
  return h('aside', {className: 'warning', role: 'note'}, icon('shield'),
    h('div', null, h('strong', null, 'Simulation uniquement'),
      h('p', null, 'Consignes non validées. Ne saisissez aucune donnée personnelle.'),
      !welcome && h('p', null, 'En cas d’urgence réelle, contactez les secours.'),
      cloud && h('p', null, 'Mode Groq · Votre texte fictif est envoyé à une API externe.')));
}

function replyText(reply) {
  return reply.text || labels[reply.action];
}

export function Current({view, synced, replies}) {
  const {record, notice, pending, paused, error} = view;
  const welcome = view.revision === 0;
  const last = replies.at(-1);
  const heading = {instruction: 'Consigne de simulation', question: 'Question', terminal: 'Orientation'};
  return h('div', {className: 'current' + (welcome ? ' welcome' : '')},
    welcome && h('img', {className: 'kit', src: '/kit.svg', alt: '', width: 238, height: 144}),
    last && h('p', {className: 'reply'}, h('span', {className: 'sr-only'}, 'Vous · '), replyText(last)),
    synced && h('p', {className: 'notice'}, 'Session synchronisée. Vérifiez l’étape affichée avant de répondre.'),
    record?.contact && h('p', {className: 'contact'}, icon('phone'), record.contact),
    record && h('p', {className: 'kind'}, heading[record.kind]),
    !record && h('h1', null, welcome ? 'Que se passe-t-il ?' : error ? 'Service indisponible' :
      paused ? 'Guidage en pause' : 'Votre situation'),
    notice && h('p', {className: error ? 'error' : 'notice'}, notice),
    record && h('h1', {className: 'instruction'}, record.text),
    pending && h('p', {className: 'pending'}, 'Interprétation proposée · ', h('strong', null, labels[pending])),
    record && h('small', {className: 'reference', title: record.protocol_id},
      record.node_id + ' · ' + record.version + ' · brouillon'));
}

const example = 'Un adulte saigne abondamment du bras';

export function Responses({view, send}) {
  const [text, setText] = React.useState('');
  const field = React.useRef(null);
  const actions = view.options.filter(action => labels[action]);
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
      }, labels[action], action === 'next' && icon('arrow')))),
    view.options.includes('message') && h('form', {onSubmit: submit},
      reportOnly && h('p', {id: 'hint'}, 'Un nouveau message interrompt cette étape.'),
      h('div', {className: 'composer'},
        h('textarea', {
          ref: field, 'aria-label': 'Message', 'aria-describedby': reportOnly ? 'hint' : undefined,
          value: text, maxLength: 500, autoComplete: 'off', rows: intake ? 2 : 1,
          placeholder: intake ? 'Décrivez la situation fictive…' : reportOnly ? 'Signaler un changement…' : 'Votre réponse…',
          onChange: e => setText(e.target.value),
          onKeyDown: e => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
          },
        }),
        h('div', {className: 'compose-tools'},
          h('small', null, text.length + ' / 500'),
          h('button', {className: 'primary', type: 'submit', disabled: !message}, 'Envoyer', icon('send')))),
      intake && h('button', {type: 'button', className: 'example', disabled: !!message,
        onClick: () => { setText(example); field.current.focus(); }},
        icon('example'), h('span', null, h('strong', null, 'Exemple fictif'), '« ' + example + ' »'), icon('arrow'))));
}

export function Recent({replies}) {
  if (replies.length < 2) return null;
  return h('details', {className: 'recent'}, h('summary', null, 'Réponses précédentes'),
    h('ol', null, replies.slice(0, -1).map((reply, i) => h('li', {key: i}, replyText(reply)))));
}
