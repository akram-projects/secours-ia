import {request, submitTurn} from './api.js';

const {useState, useEffect, useRef} = React;
const STORAGE_KEY = 'secoursia.session_id';
const initial = {view: null, health: null, busy: 'start', error: '', replies: []};

function readToken() {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeToken(value) {
  try {
    window.sessionStorage.setItem(STORAGE_KEY, value);
  } catch {
    // Ignore storage restrictions (private mode / blocked storage).
  }
}

function clearToken() {
  try {
    window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Ignore storage restrictions.
  }
}

export function useSession() {
  const [state, setState] = useState(initial);
  const token = useRef(null);
  const pending = useRef(null);

  async function init(forceNew = false) {
    if (pending.current) return;
    pending.current = {action: 'start'};
    setState(initial);
    try {
      const health = await request('/health');
      const existing = token.current || readToken();
      if (forceNew) {
        token.current = null;
        clearToken();
        if (existing) {
          try {
            await request('/sessions/' + existing, 'DELETE');
          } catch (error) {
            if (error.status !== 404) throw error;
          }
        }
      } else if (existing) {
        try {
          const view = await request('/sessions/' + existing);
          token.current = existing;
          writeToken(existing);
          setState({...initial, view, health, busy: null});
          return;
        } catch (error) {
          if (error.status !== 404) throw error;
          token.current = null;
          clearToken();
        }
      }
      const {session_id, ...view} = await request('/sessions', 'POST');
      token.current = session_id;
      writeToken(session_id);
      setState({...initial, view, health, busy: null});
    } catch {
      setState({...initial, busy: null, error: 'Connexion indisponible. Réessayez dans un instant.'});
    } finally {
      pending.current = null;
    }
  }

  function start() {
    return init(true);
  }

  function restore() {
    return init(false);
  }

  useEffect(() => { restore(); }, []);

  async function send(action, text = '') {
    if (!state.view?.options.includes(action)) return;
    const running = pending.current?.action;
    const canInterrupt = action === 'pause' || (action === 'change' && running !== 'change');
    if (running && (!canInterrupt || running === 'pause')) return;

    // Only pause or change can supersede a turn. Compare by identity, even
    // if another turn with the same action has started in the meantime.
    const turn = {action};
    pending.current = turn;
    const active = () => pending.current === turn;
    setState({...state, busy: action});
    try {
      const {view, synced} = await submitTurn(token.current, state.view.revision, action, text, active);
      if (!active()) return;
      const clear = synced || view.paused || view.error || action === 'change' || action === 'resume';
      const replies = clear ? [] : [...state.replies, {action, text}].slice(-8);
      setState({...state, view, synced, replies, busy: null});
    } catch (error) {
      if (!active()) return;
      if (error.status === 404) {
        token.current = null;
        clearToken();
      }
      setState({...initial, busy: null, error: error.status === 404
        ? 'Session expirée. Démarrez une nouvelle simulation.'
        : 'Guidage interrompu. Contactez les secours. Démarrez une nouvelle simulation pour réessayer.'});
    } finally {
      if (active()) pending.current = null;
    }
  }

  return {...state, start, restore, send};
}
