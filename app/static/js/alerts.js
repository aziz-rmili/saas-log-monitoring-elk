/* Page des alertes : règles, alertes déclenchées, notification par email. */
(function () {
  const $ = (id) => document.getElementById(id);
  const json = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const empty = (cols, text) => `<tr><td colspan="${cols}" class="text-center text-muted py-3">${text}</td></tr>`;
  const fail = (e) => LM.showAlert('danger', e.message, 6000);
  let metrics = {};

  async function load() {
    try {
      const [rules, alerts] = await Promise.all(
        ['/api/v1/alerts/rules', '/api/v1/alerts'].map((url) => LM.api(url)));
      metrics = rules.metrics;
      $('email-status').textContent = rules.email.configured
        ? `Les alertes sont envoyées par email à ${rules.email.to}.`
        : "Email non configuré : renseignez SMTP_USER, SMTP_PASSWORD et ALERT_EMAIL_TO dans le fichier .env.";
      $('rules').innerHTML = rules.items.map((r) => `
        <tr><td>${LM.esc(r.name)}</td>
          <td>${LM.esc(metrics[r.metric])} ≥ ${LM.esc(r.threshold)}${r.metric === 'slow_requests' ? ` (> ${LM.esc(r.latency_ms)} ms)` : ''}</td>
          <td>${LM.esc(r.window_minutes)} min</td><td>${LM.esc(r.service || 'Tous')}</td>
          <td><div class="form-check form-switch"><input class="form-check-input" type="checkbox" data-toggle="${LM.esc(r.id)}" ${r.enabled ? 'checked' : ''} aria-label="Règle active"></div></td>
          <td class="text-end"><button type="button" class="btn btn-sm btn-outline-danger" data-delete="${LM.esc(r.id)}">Supprimer</button></td></tr>`).join('')
        || empty(6, 'Aucune règle.');
      $('history').innerHTML = alerts.items.map((a) => `
        <tr><td class="text-nowrap">${LM.fmtDate(a.triggered_at)}</td><td>${LM.esc(a.rule_name)}</td>
          <td><span class="badge text-bg-danger">${LM.esc(a.value)}</span></td><td>${LM.esc(a.threshold)}</td><td>${LM.esc(a.notification)}</td></tr>`).join('')
        || empty(5, 'Aucune alerte pour le moment.');
    } catch (e) { fail(e); }
  }

  $('rule-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = {};
    ['name', 'metric', 'threshold', 'latency_ms', 'window_minutes', 'service'].forEach((id) => { body[id] = $(id).value; });
    try {
      await LM.api('/api/v1/alerts/rules', json('POST', body));
      $('name').value = '';
      load();
    } catch (err) { fail(err); }
  });
  $('rules').addEventListener('change', (e) => {
    const id = e.target.dataset.toggle;
    if (id) LM.api('/api/v1/alerts/rules/' + id, json('PATCH', { enabled: e.target.checked })).then(load).catch(fail);
  });
  $('rules').addEventListener('click', async (e) => {
    const id = e.target.dataset.delete;
    if (!id || !confirm('Supprimer cette règle ?')) return;
    const resp = await fetch('/api/v1/alerts/rules/' + id, { method: 'DELETE' });
    if (!resp.ok) LM.showAlert('danger', 'Suppression impossible');
    load();
  });
  $('btn-check').addEventListener('click', () => LM.api('/api/v1/alerts/check', { method: 'POST' })
    .then((r) => { LM.showAlert(r.total ? 'warning' : 'info', r.total ? `${r.total} alerte(s) déclenchée(s)` : 'Aucune nouvelle alerte', 6000); load(); })
    .catch(fail));
  $('btn-email').addEventListener('click', () => LM.api('/api/v1/alerts/test-email', { method: 'POST' })
    .then((r) => LM.showAlert('success', r.result, 8000))
    .catch(() => LM.showAlert('danger', "L'email n'a pas pu être envoyé : vérifiez le fichier .env et les logs du conteneur webapp.")));
  LM.api('/api/v1/filters').then((f) => f.service.forEach((s) => $('service').add(new Option(s, s)))).catch(() => {});
  load();
  setInterval(() => { if (!document.hidden) load(); }, 15000);
})();
