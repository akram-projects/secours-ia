import {useSession} from './useSession.js';
import {Header, Current, Responses, Recent, Footer, DialerHelp, Handover, Gesture, icon} from './components.js';
import {LocationForm} from './location.js';
import {Bilan} from './bilan.js';

const h = React.createElement;

function Resources({view, restored, getLocation, saveLocation, getBilan, writingGesture, refreshId, refresh}) {
  const [locationOpen, setLocationOpen] = React.useState(false);
  const [bilanOpen, setBilanOpen] = React.useState(false);
  const [locationStamp, setLocationStamp] = React.useState(null);
  const [writing, setWriting] = React.useState(false);

  function panel(id, symbol, label, open, toggle, content) {
    return h('section', {className: 'resource'},
      h('h2', null, h('button', {onClick: () => toggle(!open), 'aria-expanded': open, 'aria-controls': id},
        icon(symbol), label, icon('expand'))),
      h('div', {id, hidden: !open, className: 'resource-body'}, content));
  }

  return h('div', {className: 'resources'},
    panel('location', 'pin', 'Lieu de l’incident', locationOpen, setLocationOpen,
      h(LocationForm, {open: locationOpen, closed: view.relay === 'closed', restored,
        getLocation, saveLocation, onRead: setLocationStamp, saving: writing,
        onWriting: active => {
          setWriting(active);
          if (!active) refresh();
        }})),
    panel('report', 'report', 'Bilan pour les secours', bilanOpen, setBilanOpen,
      bilanOpen && (writing || writingGesture ? h('p', {role: 'status'}, 'Mise à jour du bilan…') :
        h(Bilan, {key: [view.revision, restored, refreshId, locationStamp].join('-'), getBilan, refresh}))));
}

function App() {
  const session = useSession();
  return h(SessionUI, {...session, key: session.sessionKey});
}

function SessionUI(session) {
  const [writingGesture, setWritingGesture] = React.useState(false);
  const [refreshId, setRefreshId] = React.useState(0);
  const refresh = () => setRefreshId(id => id + 1);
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
          busy && h('p', {className: 'loading'}, session.relayPending ? 'Guidage suspendu. Synchronisation…'
            : busy === 'start' ? 'Connexion…' : 'Traitement…'),
          error && h('p', {className: 'error', role: 'alert'}, error),
          !busy && view && h(Current, session),
          (session.callPending || view?.relay === 'call') && h(DialerHelp)),
        error && h('button', {className: 'primary', onClick: restore}, 'Réessayer'),
        !busy && view?.record?.kind === 'instruction' && h(Gesture, {
          key: 'gesture-' + view.revision, view, declareGesture: session.declareGesture,
          writing: writingGesture, onWriting: active => {
            setWritingGesture(active);
            if (!active) refresh();
          },
        }),
        !busy && view && h(Responses, {...session, key: view.revision}),
        view && !view.paused && h(Handover, {...session, key: 'relay-' + view.revision}),
        !busy && view && h(Recent, {replies})),
      view && h(Resources, {...session, writingGesture, refreshId, refresh})),
    h(Footer, {record: busy ? null : view?.record}));
}

ReactDOM.createRoot(document.getElementById('root')).render(h(App));
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
