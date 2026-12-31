export async function request(path, method = 'GET', body) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 20000);
  try {
    const response = await fetch('/api' + path, {
      method, cache: 'no-store', signal: controller.signal,
      headers: body ? {'Content-Type': 'application/json'} : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) {
      const error = new Error('HTTP ' + response.status);
      error.status = response.status;
      throw error;
    }
    return response.status === 204 ? null : await response.json();
  } finally {
    clearTimeout(timer);
  }
}

// Même ordre que INTERRUPT_PRIORITY côté serveur. Les options de la vue
// déterminent toujours si la transition est encore possible.
export const priority = {change: 1, pause: 2, operator: 3, on_site: 4, close: 5};

export async function submitTurn(token, revision, action, text, active) {
  const path = '/sessions/' + token;
  const submit = (revision, action, text = '') =>
    request(path + '/turn', 'POST', {revision, action, text});
  try {
    return {view: await submit(revision, action, text)};
  } catch (error) {
    if (error.status !== 409 || !active()) throw error;
    const current = await request(path);
    if (!active()) return {view: current, synced: true};
    // An interrupt must still take effect if a previous reply just committed.
    // Never apply stale free text to a different question.
    const interrupt = action === 'message' ? 'change' : action;
    if (priority[interrupt] && current.options.includes(interrupt)) {
      return {view: await submit(current.revision, interrupt)};
    }
    return {view: current, synced: true};
  }
}
