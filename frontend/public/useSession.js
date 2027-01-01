import {priority, request, submitTurn} from './api.js';
import {ui} from './i18n.js';

const STORAGE_KEY = 'secoursia.session_id';
const PAUSE_KEY = 'secoursia.pause';
const LANGUAGE_KEY = 'secoursia.interface';
const initial = {view: null, health: null, busy: 'start', error: '', replies: [], sessionKey: 0};

function read(key) {
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function store(key, value) {
  try {
    if (value) window.sessionStorage.setItem(key, value);
    else window.sessionStorage.removeItem(key);
  } catch {
    // La session reste utilisable en mémoire si le navigateur refuse le stockage.
  }
}

// Les événements du navigateur et les réponses réseau partagent le même état,
// y compris entre deux rendus React. Le jeton reste privé.
export function createSession(render) {
  let state = initial;
  let language = ui(read(LANGUAGE_KEY)).languageCode;
  let token = read(STORAGE_KEY);
  const saved = token && read(PAUSE_KEY);
  // La première version du client enregistrait simplement « 1 » pour l’appel.
  let intent = saved === '1' ? 'pause' : priority[saved] >= priority.pause ? saved : null;
  let pending = null;
  let sessionKey = 0;
  let restored = 0;
  const activity = new Set();
  let touched = false;
  let location = false;

  function update(next) {
    state = next;
    render({...state, language, callPending: intent === 'pause', relayPending: !!intent, sessionKey, restored});
  }

  // Ne retenir que la présence de données locales, jamais le texte ou le GPS.
  function setActivity(name, active) {
    if (active) {
      touched = true;
      activity.add(name);
    } else activity.delete(name);
  }

  function resetWarnings() {
    const {view} = state;
    const warnings = [];
    if (activity.has('draft') || activity.has('placeDraft')) warnings.push('eraseDraft');
    if (activity.has('voice')) warnings.push('stopVoice');
    if (location) warnings.push(location === 'unknown' ? 'erasePossiblePlace' : 'erasePlace');
    if (view && (activity.has('report') || view.revision !== 0 || view.node !== 'intake' || view.record || view.pending ||
        view.paused || view.relay || view.incident || view.observations?.length || view.error || state.replies.length)) {
      warnings.push('eraseReport');
    }
    return warnings;
  }

  function selectLanguage(code) {
    language = ui(code).languageCode;
    store(LANGUAGE_KEY, language);
    if (state.view && language !== (state.view.language || 'fr') && state.health?.languages?.includes(language)
        && !touched && !pending && !intent && !state.busy && !resetWarnings().length) {
      return init(true, true);
    }
    update(state);
  }

  function markIntent(action) {
    intent = action;
    store(PAUSE_KEY, token && action);
  }

  function forget(keepIntent = false) {
    sessionKey++;
    activity.clear();
    touched = false;
    location = false;
    token = null;
    store(STORAGE_KEY, null);
    markIntent(keepIntent ? intent : null);
  }

  function fail(error) {
    if (error.status === 404) forget();
    update({...initial, busy: null, error: error.status === 404
      ? 'Session expirée. Réessayez pour démarrer une nouvelle simulation.'
      : intent === 'pause'
        ? 'Guidage suspendu. Issue de l’appel inconnue. Réessayez pour synchroniser la session.'
        : intent ? 'Guidage suspendu. Réessayez pour enregistrer le relais ou la clôture.'
          : 'Connexion indisponible. Réessayez dans un instant.'});
  }

  async function reconcile(view, active) {
    // Une page suspendue peut avoir perdu le POST. Un relais déjà déclaré
    // ou une clôture priment toujours sur cette intention.
    if (intent && view.options.includes(intent)) {
      return (await submitTurn(token, view.revision, intent, '', active)).view;
    }
    return view;
  }

  async function init(forceNew = false, onlyIfEmpty = false) {
    const syncingRelay = pending && priority[pending.action] >= priority.pause;
    if (pending && !syncingRelay && !(forceNew && !state.busy)) return;
    const operation = {action: 'start'};
    pending = operation;
    const active = () => pending === operation;
    if (forceNew) update(initial);
    else if (!state.view || intent) update({...state, busy: 'start', error: ''});
    try {
      const health = state.health || await request('/health');
      if (!active()) return;
      let view;
      if (token) {
        try {
          const path = '/sessions/' + token;
          view = forceNew
            ? await request(path + (onlyIfEmpty ? '?only_if_empty=true' : ''), 'DELETE')
            : await request(path);
          if (!active()) return;
          // Un appel lancé pendant le remplacement suspend aussi la nouvelle session.
          if (forceNew) forget(true);
          else if (view.revision === 0 && !intent) {
            // Le lieu est indépendant de la révision, même après rechargement.
            const saved = await request(path + '/location').catch(() => null);
            if (!active()) return;
            location = saved?.confirmed ?? 'unknown';
          }
        } catch (error) {
          if (!active()) return;
          if (onlyIfEmpty && error.status === 409) {
            pending = null;
            return init();
          }
          if (error.status !== 404) throw error;
          forget(forceNew);
          update(initial);
        }
      }
      if (!active()) return;
      if (!view) {
        const selected = health.languages?.includes(language) ? language : 'fr';
        const {session_id, ...created} = await request('/sessions', 'POST', {language: selected});
        if (!active()) return;
        token = session_id;
        store(STORAGE_KEY, token);
        markIntent(intent);
        view = created;
      }
      view = await reconcile(view, active);
      if (!active()) return;
      markIntent(null);
      restored++;
      if (view.revision === state.view?.revision && !state.busy) {
        update({...state});
      } else {
        update({...initial, view, health, busy: null});
      }
    } catch (error) {
      if (active()) fail(error);
    } finally {
      if (active()) pending = null;
    }
  }

  async function send(action, text = '') {
    if (!state.view?.options.includes(action)) return;
    const running = pending?.action;
    if (running === 'start' && state.busy) return;
    if (running && running !== 'start' && (priority[action] || 0) <= (priority[running] || 0)) return;
    if (priority[action] >= priority.pause) markIntent(action);
    touched = true;

    const turn = {action};
    pending = turn;
    const active = () => pending === turn;
    update({...state, busy: action});
    try {
      let {view, synced} = await submitTurn(token, state.view.revision, action, text, active);
      if (!active()) return;
      if (action === 'resume' && intent) view = await reconcile(view, active);
      if (!active()) return;
      markIntent(null);
      const clear = synced || view.paused || view.error || action === 'change' || action === 'resume';
      const reply = {action, text};
      if (['yes', 'no', 'confirm'].includes(action)) reply.observation = view.observations?.at(-1);
      const replies = clear ? [] : [...state.replies, reply].slice(-8);
      update({...state, view, synced, replies, busy: null});
    } catch (error) {
      if (active()) fail(error);
    } finally {
      if (active()) pending = null;
    }
  }

  function pauseForCall() {
    if (state.view?.paused && pending?.action !== 'resume') return;
    if (intent) return;
    markIntent('pause');
    if (state.view?.options.includes('pause')) send('pause');
    else if (!pending) init();
    else update(state);
  }

  // Le lieu et le bilan sont indépendants du verrou et de la révision des tours.
  async function resource(path, method, body) {
    const owner = sessionKey;
    function checkOwner() {
      if (owner !== sessionKey) throw new DOMException('Session remplacée', 'InvalidStateError');
    }
    if (!token || !state.view) throw new Error('Session indisponible');
    touched = true;
    if (method === 'PUT') location = 'unknown';
    try {
      const data = await request('/sessions/' + token + path, method, body);
      checkOwner();
      if (path === '/location') location = data.confirmed ?? 'unknown';
      if (path === '/bilan' && data.location?.confirmed) location = true;
      return data;
    } catch (error) {
      checkOwner();
      if (error.status === 404 && state.view) {
        pending = null;
        fail(error);
      }
      throw error;
    }
  }

  async function declareGesture(record) {
    if (state.view?.record !== record || record?.kind !== 'instruction' || state.busy) {
      throw new Error('Fiche indisponible');
    }
    return resource('/gestures', 'POST', {
      node_id: record.node_id, emergency: state.view.incident, performed: true,
      protocol: {id: record.protocol_id, version: record.version, language: record.language},
    });
  }

  function connect() {
    init();
    function onReturn(event) {
      if (event.type === 'pageshow' && !event.persisted) return;
      if (document.visibilityState === 'visible') init();
    }
    window.addEventListener('pageshow', onReturn);
    document.addEventListener('visibilitychange', onReturn);
    return () => {
      pending = null;
      window.removeEventListener('pageshow', onReturn);
      document.removeEventListener('visibilitychange', onReturn);
    };
  }

  return {
    connect, start: () => init(true, !resetWarnings().length), restore: () => init(),
    send, pauseForCall, selectLanguage, setActivity, resetWarnings,
    getLocation: () => resource('/location'),
    saveLocation: body => resource('/location', 'PUT', body),
    getBilan: () => resource('/bilan'), declareGesture,
  };
}

export function useSession() {
  const [state, setState] = React.useState(initial);
  const [session] = React.useState(() => createSession(setState));
  React.useEffect(session.connect, [session]);
  return {...state, ...session, t: ui(state.language)};
}
