import {request, submitTurn} from './api.js';

const STORAGE_KEY = 'secoursia.session_id';
const PAUSE_KEY = 'secoursia.pause';
const initial = {view: null, health: null, busy: 'start', error: '', replies: []};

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
  let token = read(STORAGE_KEY);
  let pauseRequested = !!token && read(PAUSE_KEY) === '1';
  let pending = null;
  let sessionKey = 0;
  let restored = 0;

  function update(next) {
    state = next;
    render({...state, callPending: pauseRequested, sessionKey, restored});
  }

  function markPause(value) {
    pauseRequested = value;
    store(PAUSE_KEY, value && token ? '1' : null);
  }

  function forget() {
    sessionKey++;
    token = null;
    store(STORAGE_KEY, null);
    markPause(false);
  }

  function fail(error) {
    if (error.status === 404) forget();
    update({...initial, busy: null, error: error.status === 404
      ? 'Session expirée. Réessayez pour démarrer une nouvelle simulation.'
      : pauseRequested
        ? 'Guidage suspendu. Issue de l’appel inconnue. Réessayez pour synchroniser la session.'
        : 'Connexion indisponible. Réessayez dans un instant.'});
  }

  async function reconcile(view, active) {
    // Une page suspendue peut avoir perdu le POST. Un relais déjà déclaré
    // ou une clôture priment toujours sur cette intention.
    if (pauseRequested && view.options.includes('pause')) {
      return (await submitTurn(token, view.revision, 'pause', '', active)).view;
    }
    return view;
  }

  async function init(forceNew = false) {
    if (pending && pending.action !== 'pause' && !(forceNew && !state.busy)) return;
    const operation = {action: 'start'};
    pending = operation;
    const active = () => pending === operation;
    if (forceNew) update(initial);
    else if (!state.view || pauseRequested) update({...state, busy: 'start', error: ''});
    try {
      const health = state.health || await request('/health');
      if (!active()) return;
      let view;
      if (token) {
        try {
          view = await request('/sessions/' + token, forceNew ? 'DELETE' : 'GET');
          if (!active()) return;
          if (forceNew) forget();
        } catch (error) {
          if (!active()) return;
          if (error.status !== 404) throw error;
          forget();
          update(initial);
        }
      }
      if (!active()) return;
      if (!view) {
        const {session_id, ...created} = await request('/sessions', 'POST');
        if (!active()) return;
        token = session_id;
        store(STORAGE_KEY, token);
        markPause(pauseRequested);
        view = created;
      }
      view = await reconcile(view, active);
      if (!active()) return;
      markPause(false);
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
    const canInterrupt = action === 'pause' || (action === 'change' && running !== 'change');
    if (running && running !== 'start' && (!canInterrupt || running === 'pause')) return;

    const turn = {action};
    pending = turn;
    const active = () => pending === turn;
    update({...state, busy: action});
    try {
      let {view, synced} = await submitTurn(token, state.view.revision, action, text, active);
      if (!active()) return;
      if (action === 'resume' && pauseRequested) view = await reconcile(view, active);
      if (!active()) return;
      markPause(false);
      const clear = synced || view.paused || view.error || action === 'change' || action === 'resume';
      const replies = clear ? [] : [...state.replies, {action, text}].slice(-8);
      update({...state, view, synced, replies, busy: null});
    } catch (error) {
      if (active()) fail(error);
    } finally {
      if (active()) pending = null;
    }
  }

  function pauseForCall() {
    if (state.view?.paused && pending?.action !== 'resume') return;
    markPause(true);
    if (state.view?.options.includes('pause')) send('pause');
    else if (!pending) init();
    else update(state);
  }

  // Le lieu et le bilan sont indépendants du verrou et de la révision des tours.
  async function resource(path, method, body) {
    const owner = sessionKey;
    if (!token || !state.view) throw new Error('Session indisponible');
    try {
      const data = await request('/sessions/' + token + path, method, body);
      if (owner !== sessionKey) throw new Error('Session remplacée');
      return data;
    } catch (error) {
      if (error.status === 404 && owner === sessionKey && state.view) {
        pending = null;
        fail(error);
      }
      throw error;
    }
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
    connect, start: () => init(true), restore: () => init(), send, pauseForCall,
    getLocation: () => resource('/location'),
    saveLocation: body => resource('/location', 'PUT', body),
    getBilan: () => resource('/bilan'),
  };
}

export function useSession() {
  const [state, setState] = React.useState(initial);
  const [session] = React.useState(() => createSession(setState));
  React.useEffect(session.connect, [session]);
  return {...state, ...session};
}
