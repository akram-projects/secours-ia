import {locationLines} from './bilan.js';

const TIMEOUT = 10000;
const unavailable = 'Position GPS indisponible.';
const timeout = 'Délai de localisation dépassé.';

// Une seule demande à la fois. L’API GPS ne permet pas d’annuler ses callbacks.
export function locate(success, failure) {
  let active = true;
  const timer = setTimeout(() => finish(null, timeout), TIMEOUT);
  function cancel() {
    active = false;
    clearTimeout(timer);
  }
  function finish(gps, error) {
    if (!active) return;
    cancel();
    if (error) failure(error);
    else success(gps);
  }

  try {
    if (!window.isSecureContext) {
      finish(null, 'Le GPS nécessite une connexion sécurisée.');
    } else if (!navigator.geolocation) {
      finish(null, unavailable);
    } else {
      navigator.geolocation.getCurrentPosition(({coords}) => {
        const {latitude, longitude, accuracy} = coords;
        if (!Number.isFinite(latitude) || Math.abs(latitude) > 90 ||
            !Number.isFinite(longitude) || Math.abs(longitude) > 180) {
          finish(null, unavailable);
          return;
        }
        const gps = {latitude, longitude};
        if (Number.isFinite(accuracy) && accuracy >= 0 && accuracy <= 100000) gps.accuracy_m = accuracy;
        finish(gps);
      }, error => finish(null, error.code === 1 ? 'Accès à la position refusé.' :
        error.code === 3 ? timeout : unavailable),
      {enableHighAccuracy: true, maximumAge: 0, timeout: TIMEOUT});
    }
  } catch {
    finish(null, unavailable);
  }
  return cancel;
}

export function locationDraft(saved) {
  const {address, landmark, latitude, longitude, accuracy_m} = saved || {};
  const gps = latitude != null && longitude != null ? {latitude, longitude, accuracy_m} : null;
  return {address: address || '', landmark: landmark || '', gps};
}

export function locationInput({address, landmark, gps}) {
  address = address.trim();
  landmark = landmark.trim();
  if ((!address && !landmark && !gps) || address.length > 300 || landmark.length > 300) return null;
  const input = {...gps, confirmed: true};
  if (address) input.address = address;
  if (landmark) input.landmark = landmark;
  return input;
}

export async function confirmLocation(input, saveLocation, getLocation) {
  try {
    return {location: await saveLocation(input), confirmed: true};
  } catch (error) {
    // Le serveur a pu valider l'écriture avant la coupure. Relire sans rejouer le PUT.
    if (error.name === 'InvalidStateError' || [404, 409, 422].includes(error.status)) throw error;
    const location = await getLocation();
    const confirmed = location.confirmed && ['address', 'landmark', 'latitude', 'longitude', 'accuracy_m']
      .every(key => (location[key] ?? null) === (input[key] ?? null));
    return {location, confirmed};
  }
}

export function LocationForm({open, closed, restored, getLocation, saveLocation, onRead, saving, onWriting}) {
  const h = React.createElement;
  const [saved, setSaved] = React.useState(null);
  const [draft, setDraft] = React.useState(null);
  const [retry, setRetry] = React.useState(0);
  const [loading, setLoading] = React.useState(false);
  const [locating, setLocating] = React.useState(false);
  const [error, setError] = React.useState('');
  const [readError, setReadError] = React.useState(false);
  const cancel = React.useRef(null);
  const writing = React.useRef(false);

  React.useEffect(() => {
    if (!open || writing.current) return;
    let current = true;
    setReadError(false);
    setLoading(true);
    getLocation().then(location => {
      if (current) {
        setSaved(location);
        onRead(location.updated_at);
      }
    }).catch(() => {
      if (current) setReadError(true);
    }).finally(() => {
      if (current) setLoading(false);
    });
    return () => { current = false; };
  }, [open, restored, retry, getLocation, onRead]);

  React.useEffect(() => {
    if (!open || closed) {
      setLocating(false);
      setError('');
    }
    if (closed) setDraft(null);
    return () => cancel.current?.();
  }, [open, closed]);

  function edit(next) {
    cancel.current?.();
    setLocating(false);
    setError('');
    setDraft(next);
  }

  const fields = draft || locationDraft(saved);
  const input = locationInput(fields);

  function requestGPS() {
    setError('');
    setLocating(true);
    setDraft(fields);
    cancel.current = locate(gps => {
      setLocating(false);
      setDraft({...fields, gps});
    }, message => {
      setLocating(false);
      setError(message + ' Vous pouvez saisir une adresse ou un repère.');
    });
  }

  async function confirm() {
    if (!input || loading || writing.current || closed) return;
    cancel.current?.();
    setLocating(false);
    writing.current = true;
    onWriting(true);
    setError('');
    try {
      const {location, confirmed} = await confirmLocation(input, saveLocation, getLocation);
      setSaved(location);
      onRead(location.updated_at);
      setReadError(false);
      if (confirmed) setDraft(null);
      else setError('Ce brouillon ne correspond pas au lieu enregistré. Vérifiez-le avant de réessayer.');
    } catch {
      setError('Enregistrement non confirmé. Vérifiez votre brouillon et réessayez.');
    } finally {
      writing.current = false;
      onWriting(false);
    }
  }

  function field(name, label) {
    return h('label', null, label,
      h('input', {type: 'text', value: fields[name], maxLength: 300, autoComplete: 'off', spellCheck: false,
        onChange: event => edit({...fields, [name]: event.target.value})}));
  }

  if (!open) return null;
  const editing = !closed && (!saved?.confirmed || draft);
  return h(React.Fragment, null,
    loading && h('p', {role: 'status'}, 'Vérification du lieu…'),
    readError && h('div', {className: 'tools'},
      h('p', {role: 'alert'}, 'Lieu enregistré indisponible.'),
      h('button', {onClick: () => setRetry(retry + 1)}, 'Relire le lieu')),
    saved?.confirmed && h('div', {className: 'place', role: 'status'},
      h('strong', null, 'Dernier lieu confirmé'),
      locationLines(saved).map(line => h('p', {key: line}, line))),
    closed && !saved?.confirmed && !loading && !readError && h('p', null, 'Lieu inconnu'),
    !closed && !editing && h('div', {className: 'tools'},
      h('button', {onClick: () => edit(fields)}, 'Modifier le lieu')),
    editing && h('fieldset', {disabled: saving},
      h('legend', null, 'Lieu à confirmer'),
      h('p', {className: 'notice'}, 'Facultatif. Le GPS indique votre position réelle. Pour la démo, utilisez un repère fictif.'),
      h('div', {className: 'tools'},
        locating ? h('button', {onClick: () => edit(draft)}, 'Annuler la recherche GPS') :
          h('button', {onClick: requestGPS}, 'Obtenir ma position GPS'),
        fields.gps && h('button', {onClick: () => edit({...fields, gps: null})}, 'Retirer le GPS')),
      h('div', {role: 'status'},
        locating && h('p', null, 'Recherche de la position…'),
        fields.gps && locationLines({...fields.gps, confirmed: true}).map(line => h('p', {key: line}, line))),
      field('address', 'Adresse'),
      field('landmark', 'Repère'),
      h('p', {className: 'notice'}, saved?.confirmed || readError
        ? 'La confirmation remplace le lieu enregistré par les informations ci-dessus.'
        : 'Seul le lieu confirmé sera enregistré dans cette session.'),
      error && h('p', {className: 'error', role: 'alert'}, error),
      h('div', {className: 'tools'},
        h('button', {className: 'primary', disabled: !input || loading, onClick: confirm},
          saving ? 'Enregistrement…' : 'Confirmer le lieu'),
        draft && h('button', {onClick: () => edit(null)}, 'Annuler'))));
}
