const sessions = {active: 'active', paused: 'suspendue', closed: 'clôturée'};
const courses = {bleeding: 'Hémorragie', cardiac_arrest: 'Suspicion d’arrêt cardiaque', choking: 'Étouffement'};
const answers = {yes: 'Oui', no: 'Non'};
const date = seconds => new Date(seconds * 1000).toLocaleString('fr-FR');

export function locationLines(location) {
  if (!location?.confirmed) return ['Lieu inconnu'];
  const {address, landmark, latitude, longitude, accuracy_m} = location;
  const lines = [];
  if (address) lines.push('Adresse · ' + address);
  if (landmark) lines.push('Repère · ' + landmark);
  if (latitude != null && longitude != null) {
    lines.push('Latitude ' + latitude + ' · Longitude ' + longitude);
    if (accuracy_m != null) lines.push('Précision GPS · ' + accuracy_m + ' m');
  }
  return lines;
}

// Même sélection de champs pour la lecture et la copie. Aucun historique libre.
export function bilanSections(bilan) {
  const {session_status, revision, generated_at, clinical_ready, disclaimer,
    incident, care_status, confirmed_observations, declared_actions} = bilan;
  const observations = confirmed_observations.map(({emergency, question, answer}, i) =>
    (i + 1) + '. ' + courses[emergency] + ' · ' + (question || 'Question d’origine indisponible') +
    ' — Réponse du témoin : ' + answers[answer]);
  const gestures = declared_actions.status === 'none_declared' ? ['Aucun geste déclaré'] :
    declared_actions.items.map(({emergency, text, declared_at}) =>
      date(declared_at) + ' · ' + courses[emergency] + ' — ' + text);
  return [
    ['Bilan SecoursIA', [
      'Session ' + sessions[session_status] + ' · Révision ' + revision + ' · ' + date(generated_at),
      ...(clinical_ready ? [] : [disclaimer]),
    ]],
    ['Lieu', locationLines(bilan.location)],
    [incident.status === 'identified' ? 'Dernier incident identifié' : 'Incident', [incident.label]],
    [care_status.code === 'call_in_progress_unknown_outcome' ? 'Appel' : 'Prise en charge', [care_status.label]],
    ['Réponses confirmées', observations.length ? observations : ['Aucune réponse confirmée']],
    ['Gestes déclarés', [...gestures, declared_actions.note]],
  ];
}

export function bilanText(sections) {
  return sections.map(([title, lines]) => [title, ...lines].join('\n')).join('\n\n');
}

export function Bilan({getBilan, refresh}) {
  const h = React.createElement;
  const [sections, setSections] = React.useState(null);
  const [failed, setFailed] = React.useState(false);
  const [copy, setCopy] = React.useState('');
  const manual = React.useRef(null);

  React.useEffect(() => {
    let current = true;
    getBilan().then(data => {
      if (current) setSections(bilanSections(data));
    }).catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [getBilan]);

  React.useEffect(() => {
    if (copy === 'manual') {
      manual.current.focus();
      manual.current.select();
    }
  }, [copy]);

  async function copyBilan() {
    setCopy('pending');
    try {
      await navigator.clipboard.writeText(bilanText(sections));
      setCopy('done');
    } catch {
      setCopy('manual');
    }
  }

  if (!sections && !failed) return h('p', {role: 'status'}, 'Chargement du bilan…');
  return h(React.Fragment, null,
    failed && h('p', {className: 'error', role: 'alert'}, 'Bilan indisponible. Vous pouvez réessayer.'),
    h('div', {className: 'tools'},
      sections && h('button', {className: 'primary', disabled: copy === 'pending', onClick: copyBilan}, 'Copier le bilan'),
      h('button', {onClick: refresh}, 'Actualiser le bilan')),
    h('p', {role: 'status'}, copy === 'done' ? 'Bilan copié.' :
      copy === 'manual' ? 'Copie automatique indisponible. Sélectionnez le texte et copiez-le manuellement.' : ''),
    copy === 'manual' && h('textarea', {className: 'manual-copy', ref: manual, readOnly: true,
      'aria-label': 'Texte du bilan à copier', value: bilanText(sections)}),
    sections && h('article', {className: 'bilan'}, sections.map(([title, lines]) =>
      h('section', {key: title}, h('h3', null, title),
        lines.map((line, index) => h('p', {key: index}, line))))));
}
