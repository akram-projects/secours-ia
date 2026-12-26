import {useSession} from './useSession.js';
import {Header, Warning, Current, Responses, Recent} from './components.js';

const h = React.createElement;

function App() {
  const session = useSession();
  const {view, health, busy, error, replies, start} = session;
  const current = React.useRef(null);

  React.useEffect(() => {
    if (!busy && (error || view?.revision > 0)) {
      current.current.focus({preventScroll: true});
      window.scrollTo(0, 0);
    }
  }, [view, busy, error]);

  return h(React.Fragment, null,
    h(Header, session),
    h('main', null,
      h(Warning, {cloud: health?.classifier === 'groq', welcome: !busy && view?.revision === 0}),
      h('section', {className: 'panel', 'aria-label': 'Conversation'},
        h('div', {ref: current, tabIndex: -1, 'aria-live': 'polite', 'aria-atomic': true},
          busy && h('p', {className: 'loading'}, busy === 'start' ? 'Connexion…' : 'Traitement…'),
          error && h('p', {className: 'error', role: 'alert'}, error),
          !busy && view && h(Current, session)),
        error && h('button', {className: 'primary', onClick: start}, 'Réessayer'),
        !busy && view && h(Responses, {...session, key: view.revision}),
        !busy && view && h(Recent, {replies}))),
    h('footer', null,
      h('details', null, h('summary', null, 'Numéros indicatifs · Aucun appel réel'),
        h('p', null, 'Numéros à vérifier avant déploiement.'),
        h('div', {className: 'numbers'}, h('span', null, '141 · SAMU'),
          h('span', null, '15 · Protection civile'), h('span', null, '112 · Mobile'))),
      h('small', null, 'Équipe 18 · Simulation adulte')));
}

ReactDOM.createRoot(document.getElementById('root')).render(h(App));
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
