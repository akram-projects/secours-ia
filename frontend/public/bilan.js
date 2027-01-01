import {observationLabel, ui} from './i18n.js';

export function locationLines(location, t = ui()) {
  if (!location?.confirmed) return [t.unknownPlace];
  const {address, landmark, latitude, longitude, accuracy_m} = location;
  const lines = [];
  if (address) lines.push(t.address + ' · ' + address);
  if (landmark) lines.push(t.landmark + ' · ' + landmark);
  if (latitude != null && longitude != null) {
    const number = n => t.languageCode === 'fr' ? String(n) : '\u2066' + n + '\u2069';
    lines.push(t.latitude + ' ' + number(latitude) + ' · ' + t.longitude + ' ' + number(longitude));
    if (accuracy_m != null) lines.push(t.accuracy + ' · ' + number(accuracy_m) + ' ' + t.metres);
  }
  return lines;
}

// Même sélection de champs pour la lecture et la copie. Aucun historique libre.
export function bilanSections(bilan, t = ui()) {
  const date = seconds => new Date(seconds * 1000).toLocaleString(t.languageCode === 'fr' ? 'fr-FR' : 'ar-MA');
  const {session_status, revision, generated_at, clinical_ready, disclaimer,
    incident, care_status, confirmed_observations, declared_actions} = bilan;
  const observations = confirmed_observations.map((entry, i) =>
    (i + 1) + '. ' + t[entry.emergency] + ' · ' + (entry.question || t.questionMissing) +
    ' — ' + t.witness + ' : ' + observationLabel(entry, t));
  const gestures = declared_actions.status === 'none_declared' ? [t.noActions] :
    declared_actions.items.map(({emergency, text, declared_at}) =>
      date(declared_at) + ' · ' + t[emergency] + ' — ' + text);
  return [
    [t.report, [
      t.session + ' ' + t[session_status] + ' · ' + t.revision + ' ' + revision + ' · ' + date(generated_at),
      ...(clinical_ready ? [] : [t.translate(disclaimer)]),
    ]],
    [t.place, locationLines(bilan.location, t)],
    [incident.status === 'identified' ? t.lastIncident : t.incident, [t.translate(incident.label)]],
    [care_status.code === 'call_in_progress_unknown_outcome' ? t.call : t.care, [t.translate(care_status.label)]],
    [t.observations, observations.length ? observations : [t.noAnswers]],
    [t.actions, [...gestures, t.translate(declared_actions.note)]],
  ];
}

export function bilanText(sections) {
  return sections.map(([title, lines]) => [title, ...lines].join('\n')).join('\n\n');
}

export function Bilan({getBilan, refresh, t}) {
  const h = React.createElement;
  const [report, setReport] = React.useState(null);
  const sections = report && bilanSections(report, t);
  const [failed, setFailed] = React.useState(false);
  const [copy, setCopy] = React.useState('');
  const manual = React.useRef(null);

  React.useEffect(() => {
    let current = true;
    getBilan().then(data => {
      if (current) setReport(data);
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

  if (!sections && !failed) return h('p', {role: 'status'}, t.loadingReport);
  return h(React.Fragment, null,
    failed && h('p', {className: 'error', role: 'alert'}, t.reportError),
    h('div', {className: 'tools'},
      sections && h('button', {className: 'primary', disabled: copy === 'pending', onClick: copyBilan}, t.copy),
      h('button', {onClick: refresh}, t.refresh)),
    h('p', {role: 'status'}, copy === 'done' ? t.copied :
      copy === 'manual' ? t.manual : ''),
    copy === 'manual' && h('textarea', {className: 'manual-copy', ref: manual, readOnly: true,
      'aria-label': t.copyText, value: bilanText(sections)}),
    sections && h('article', {className: 'bilan'}, sections.map(([title, lines]) =>
      h('section', {key: title}, h('h3', null, title),
        lines.map((line, index) => h('p', {key: index}, line))))));
}
