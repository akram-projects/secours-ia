import {useSession} from './useSession.js';
import {Header, Current, Responses, Recent, Footer, DialerHelp} from './components.js';

const h = React.createElement;

function App() {
  const session = useSession();
  const {view, busy, error, replies, restore} = session;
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
      h('section', {className: 'panel', 'aria-label': 'Conversation'},
        h('div', {ref: current, tabIndex: -1, 'aria-live': 'polite', 'aria-atomic': true},
          busy && h('p', {className: 'loading'}, session.callPending ? 'Guidage suspendu. Synchronisation…'
            : busy === 'start' ? 'Connexion…' : 'Traitement…'),
          error && h('p', {className: 'error', role: 'alert'}, error),
          !busy && view && h(Current, session),
          (session.callPending || view?.relay === 'call') && h(DialerHelp)),
        error && h('button', {className: 'primary', onClick: restore}, 'Réessayer'),
        !busy && view && h(Responses, {...session, key: view.revision}),
        !busy && view && h(Recent, {replies}))),
    h(Footer, {record: busy ? null : view?.record}));
}

ReactDOM.createRoot(document.getElementById('root')).render(h(App));
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
