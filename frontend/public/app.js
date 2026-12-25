'use strict';

const h = React.createElement;
const labels = {
  yes: 'Oui',
  no: 'Non',
  unknown: 'Je ne sais pas',
  next: 'Suite',
  confirm: 'Confirmer',
  reject: 'Corriger',
  pause: 'Simuler l’appel / suspendre',
  resume: 'Reprendre sans guidage professionnel',
  change: 'La situation a changé',
};

async function request(path, method = 'GET', body) {
  const res = await fetch('/api' + path, {
    method, cache: 'no-store',
    headers: body ? {'Content-Type': 'application/json'} : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw Error('HTTP ' + res.status);
  return res.status === 204 ? null : res.json();
}

function Emergency({view, canPause, canChange, onAction}) {
  return h('section', {className: 'emergency', 'aria-label': 'Accès aux secours'},
    view?.record?.contact && h('p', {className: 'contact', role: 'status'}, view.record.contact),
    h('div', {className: 'urgent-actions'},
      h('button', {className: 'danger', disabled: !canPause, onClick: () => onAction('pause')},
        h('svg', {viewBox: '0 0 24 24', width: 18, height: 18, 'aria-hidden': true},
          h('path', {fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinejoin: 'round',
            d: 'M5 3h4l2 5-3 2a14 14 0 0 0 6 6l2-3 5 2v4a2 2 0 0 1-2 2A18 18 0 0 1 3 5a2 2 0 0 1 2-2Z'})),
        labels.pause),
      canChange && h('button', {className: 'change', onClick: () => onAction('change')}, labels.change)),
    h('small', null, 'Aucun appel réel. Numéros à vérifier avant déploiement.'),
    h('div', {className: 'numbers'},
      h('span', null, '141 · SAMU'), h('span', null, '15 · Protection civile'), h('span', null, '112 · Mobile')));
}

function Current({view, busy, error, syncNotice}) {
  const record = view?.record;
  return h('div', {className: 'current', 'aria-live': 'polite', 'aria-atomic': true},
    error && h('p', {role: 'alert', className: 'error'}, error),
    syncNotice && h('p', {role: 'status'}, syncNotice),
    busy ? h('p', {className: 'meta'}, 'Traitement…') :
      h(React.Fragment || 'div', null,
        view?.notice && h('p', {className: view.error ? 'error' : ''}, view.notice),
        record && h('div', null,
          h('div', {className: 'eyebrow'}, {
            instruction: 'CONSIGNE DE SIMULATION', question: 'QUESTION', terminal: 'ORIENTATION',
          }[record.kind]),
          h('p', {className: 'instruction'}, record.text),
          h('small', null, record.node_id + ' · ' + record.version + ' · brouillon')),
        view?.pending && h('p', {className: 'pending'}, 'Interprétation proposée : ',
          h('strong', null, labels[view.pending]))));
}

class App extends React.Component {
  constructor(props) {
    super(props);
    this.state = {
      token: null, view: null, health: null, text: '', busy: true,
      error: '', syncNotice: '', history: [],
    };
    this.inflight = null;
    this.generation = 0;
  }

  componentDidMount() {
    this.start();
  }

  async start() {
    if (this.inflight) return;
    this.inflight = 'start';
    const previous = this.state.token;
    this.setState({busy: true, error: '', syncNotice: '', view: null, health: null, text: '', history: []});
    try {
      const health = await request('/health');
      if (previous) await request('/sessions/' + previous, 'DELETE');
      const view = await request('/sessions', 'POST');
      this.setState({token: view.session_id, view, health});
    } catch {
      this.setState({error: 'Connexion indisponible. Réessayez avec « Nouvelle session ».'});
    } finally {
      this.inflight = null;
      this.setState({busy: false});
    }
  }

  async send(action, text = '') {
    const {token, view} = this.state;
    const interrupt = action === 'pause' || action === 'change';
    if (!token || !view?.options.includes(action)) return;
    if (this.inflight && (!interrupt || this.inflight === 'pause' || this.inflight === action)) return;

    const generation = ++this.generation;
    const active = () => this.generation === generation;
    this.inflight = action;
    const path = '/sessions/' + token;
    const submit = (revision, choice, message = '') =>
      request(path + '/turn', 'POST', {revision, action: choice, text: message});
    // Hide the old card immediately. A later pause or change supersedes this request.
    this.setState({busy: true, error: '', syncNotice: ''});
    try {
      let next;
      let syncNotice = '';
      try {
        next = await submit(view.revision, action, text);
      } catch (e) {
        if (!active() || e.message !== 'HTTP 409') throw e;
        const current = await request(path);
        if (!active()) return;
        if (current.paused) {
          next = current;
        } else if (interrupt || action === 'message') {
          // Never replay free text against a different question.
          next = await submit(current.revision, interrupt ? action : 'change');
        } else {
          next = current;
          syncNotice = 'Session synchronisée. Vérifiez l’étape affichée avant de répondre.';
        }
      }
      if (!active()) return;
      this.setState(state => ({
        view: next, text: '', syncNotice,
        history: syncNotice ? state.history : [...state.history, {
          user: action === 'message' ? text : labels[action],
          reply: [next.notice, next.record?.node_id].filter(Boolean).join(' '),
        }].slice(-8),
      }));
    } catch (e) {
      if (!active()) return;
      this.setState({
        view: null, text: '',
        error: e.message === 'HTTP 404'
          ? 'Session expirée. Démarrez une nouvelle simulation.'
          : 'Guidage interrompu. Contactez les secours. Démarrez une nouvelle simulation pour réessayer.',
      });
    } finally {
      if (active()) {
        this.inflight = null;
        this.setState({busy: false});
      }
    }
  }

  render() {
    const {view, busy, error, syncNotice, health, text, history} = this.state;
    const options = view?.options || [];
    const hasText = !!text.trim();
    const actions = options.filter(x => !['pause', 'change', 'message'].includes(x));
    const reportOnly = view?.pending || view?.record?.kind === 'instruction';
    const intake = view?.node === 'intake' && !view.paused;
    return h('main', null,
      h('header', null,
        h('h1', null, 'Secours', h('span', null, 'IA')),
        h('button', {className: 'reset', disabled: busy, onClick: () => this.start()}, 'Nouvelle session')),
      h('section', {className: 'warning', role: 'note'},
        h('strong', null, 'Simulation uniquement'),
        h('p', null, 'Consignes non validées. En cas d’urgence réelle, contactez les secours. Ne saisissez aucune donnée personnelle.'),
        health?.classifier === 'groq' && h('p', null, 'Mode Groq : votre texte fictif est envoyé à une API externe.')),
      h(Emergency, {
        view: busy ? null : view,
        canPause: options.includes('pause') && this.inflight !== 'pause',
        canChange: options.includes('change') && (!intake || busy)
          && !['change', 'pause'].includes(this.inflight),
        onAction: action => this.send(action),
      }),
      h('section', {className: 'panel', 'aria-label': 'Conversation'},
        h(Current, {view, busy, error, syncNotice}),
        !busy && actions.length > 0 && h('div', {className: 'actions'},
          actions.map(action => h('button', {
            key: action, disabled: hasText, onClick: () => this.send(action),
            className: ['resume', 'confirm', 'next'].includes(action) ? 'primary' : '',
          }, labels[action]))),
        options.includes('message') && h('form', {
          onSubmit: e => { e.preventDefault(); if (hasText) this.send('message', text.trim()); },
        },
          h('label', {htmlFor: 'message'}, 'Message'),
          intake && h('p', {className: 'example', id: 'hint'}, 'Exemple fictif : « Un adulte saigne abondamment du bras ».'),
          reportOnly && h('p', {className: 'example', id: 'hint'}, 'Un nouveau message interrompt cette étape.'),
          h('div', {className: 'input-row'},
            h('input', {
              id: 'message', placeholder: intake ? 'Cas fictif…' :
                reportOnly ? 'Changement…' : 'Votre réponse…',
              'aria-describedby': intake || reportOnly ? 'hint' : undefined,
              value: text, maxLength: 500, disabled: busy, autoComplete: 'off',
              onChange: e => this.setState({text: e.target.value}),
            }),
            h('button', {className: 'primary', type: 'submit', disabled: busy || !hasText}, 'Envoyer'))),
        !busy && view && !view.paused && history.length > 0 && h('details', null,
          h('summary', null, 'Historique récent'),
          history.map((entry, i) => h('div', {className: 'history', key: i},
            h('strong', null, entry.user), h('p', null, entry.reply))))),
      h('footer', null, 'Équipe 18 · Simulation adulte',
        health && h('small', null, [health.graph, health.classifier, health.repository].join(' · '))));
  }
}

const root = document.getElementById('root');
if (ReactDOM.createRoot) ReactDOM.createRoot(root).render(h(App));
else ReactDOM.render(h(App), root);
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
