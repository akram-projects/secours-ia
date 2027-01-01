import {useSession} from './useSession.js';
import {Header, Current, Responses, Recent, Footer, DialerHelp, Handover, Gesture, icon} from './components.js';
import {LocationForm} from './location.js';
import {Bilan} from './bilan.js';
import {languages} from './i18n.js';
import {useVoiceMode} from './voice.js';

const h = React.createElement;

function Resources({view, restored, getLocation, saveLocation, getBilan, writingGesture, refreshId, refresh, setActivity, t}) {
  const [locationOpen, setLocationOpen] = React.useState(false);
  const [bilanOpen, setBilanOpen] = React.useState(false);
  const [locationStamp, setLocationStamp] = React.useState(null);
  const [writing, setWriting] = React.useState(false);

  React.useLayoutEffect(() => {
    setActivity('report', bilanOpen);
    return () => setActivity('report', false);
  }, [bilanOpen, setActivity]);

  function panel(id, symbol, label, open, toggle, content) {
    return h('section', {className: 'resource'},
      h('h2', null, h('button', {onClick: () => toggle(!open), 'aria-expanded': open, 'aria-controls': id},
        icon(symbol), label, icon('expand'))),
      h('div', {id, hidden: !open, className: 'resource-body'}, content));
  }

  return h('div', {className: 'resources'},
    panel('location', 'pin', t.locationPanel, locationOpen, setLocationOpen,
      h(LocationForm, {t, open: locationOpen, closed: view.relay === 'closed', restored,
        getLocation, saveLocation, setActivity, onRead: setLocationStamp, saving: writing,
        onWriting: active => {
          setWriting(active);
          if (!active) refresh();
        }})),
    panel('report', 'report', t.reportPanel, bilanOpen, setBilanOpen,
      bilanOpen && (writing || writingGesture ? h('p', {role: 'status'}, t.updating) :
        h(Bilan, {t, key: [view.revision, restored, refreshId, locationStamp].join('-'), getBilan, refresh}))));
}

function Language({t, selectLanguage, health, view, busy}) {
  const language = view?.language || 'fr';
  return h('div', {className: 'languages'},
    h('label', null, t.language,
      h('select', {value: t.languageCode, disabled: busy === 'start', onChange: e => selectLanguage(e.target.value)},
        Object.entries(languages).map(([code, name]) =>
          h('option', {key: code, value: code, lang: code}, name)))),
    view && language !== t.languageCode && h('p', {role: 'status'}, t.useLanguage, ' · ',
      h('bdi', {lang: language}, languages[language]),
      health?.languages?.includes(t.languageCode) && ' · ' + t.nextLanguage));
}

function App() {
  const session = useSession();
  React.useLayoutEffect(() => {
    document.documentElement.lang = session.t.languageCode;
    document.documentElement.dir = session.t.languageCode === 'fr' ? 'ltr' : 'rtl';
    document.title = 'SecoursIA | ' + session.t.demo;
  }, [session.t]);
  return h(SessionUI, {...session, key: session.sessionKey});
}

function SessionUI(session) {
  const mode = useVoiceMode(session);
  const [writingGesture, setWritingGesture] = React.useState(false);
  const [refreshId, setRefreshId] = React.useState(0);
  const refresh = () => setRefreshId(id => id + 1);
  const {view, busy, error, replies, restore, t} = session;
  const current = React.useRef(null);

  React.useEffect(() => {
    if (!busy && (error || view?.revision > 0 || session.sessionKey > 0)) {
      current.current.focus({preventScroll: true});
      window.scrollTo(0, 0);
    }
  }, [view, busy, error, session.sessionKey]);

  return h(React.Fragment, null,
    h(Header, {...session, stopVoice: mode.stop}),
    h('main', null,
      h(Language, session),
      h('section', {className: 'panel', 'aria-label': t.conversation},
        h('div', {ref: current, tabIndex: -1, 'aria-live': 'polite', 'aria-atomic': true},
          busy && h('p', {className: 'loading'}, session.relayPending ? t.syncing
            : busy === 'start' ? t.connecting : t.processing),
          error && h('p', {className: 'error', role: 'alert'}, t.translate(error)),
          !busy && view && h(Current, session),
          (session.callPending || view?.relay === 'call') && h(DialerHelp, {t})),
        error && h('button', {className: 'primary', onClick: restore}, t.retry),
        !busy && view?.record?.kind === 'instruction' && h(Gesture, {
          key: 'gesture-' + view.revision, view, t, declareGesture: session.declareGesture,
          writing: writingGesture, onWriting: active => {
            setWritingGesture(active);
            if (!active) refresh();
          },
        }),
        !busy && view && h(Responses, {...session, mode, key: view.revision}),
        view && !view.paused && h(Handover, {...session, key: 'relay-' + view.revision}),
        !busy && view && h(Recent, {replies, t})),
      view && h(Resources, {...session, writingGesture, refreshId, refresh})),
    h(Footer, {t, record: busy ? null : view?.record}));
}

ReactDOM.createRoot(document.getElementById('root')).render(h(App));
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
