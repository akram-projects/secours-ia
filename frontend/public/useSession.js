import {request, submitTurn} from './api.js';

const {useState, useEffect, useRef} = React;
const initial = {view: null, health: null, busy: 'start', error: '', replies: []};

export function useSession() {
  const [state, setState] = useState(initial);
  const token = useRef(null);
  const pending = useRef(null);

  async function start() {
    if (pending.current) return;
    pending.current = {action: 'start'};
    setState(initial);
    try {
      const health = await request('/health');
      if (token.current) await request('/sessions/' + token.current, 'DELETE');
      const {session_id, ...view} = await request('/sessions', 'POST');
      token.current = session_id;
      setState({...initial, view, health, busy: null});
    } catch {
      setState({...initial, busy: null, error: 'Connexion indisponible. Réessayez dans un instant.'});
    } finally {
      pending.current = null;
    }
  }

  useEffect(() => { start(); }, []);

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
      setState({...initial, busy: null, error: error.status === 404
        ? 'Session expirée. Démarrez une nouvelle simulation.'
        : 'Guidage interrompu. Contactez les secours. Démarrez une nouvelle simulation pour réessayer.'});
    } finally {
      if (active()) pending.current = null;
    }
  }

  return {...state, start, send};
}
