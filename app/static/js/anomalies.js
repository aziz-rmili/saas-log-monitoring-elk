/* Page des anomalies : résultats du modèle Isolation Forest. */
(function () {
  const $ = (id) => document.getElementById(id);
  const show = (render) => (d, t) => t === 'display' ? render(d) : d;
  // lien vers les logs de la tranche de 15 minutes
  const link = (row) => {
    const start = new Date(row.start), end = new Date(start.getTime() + 15 * 60000 - 1);
    const p = new URLSearchParams({ service: row.service, from: start.toISOString(), to: end.toISOString() });
    return `<a class="btn btn-sm btn-outline-primary text-nowrap" href="/results?${LM.esc(p.toString())}">Voir les logs</a>`;
  };
  const table = new DataTable('#anomaly-table', {
    data: [], order: [[2, 'desc']], pageLength: 25, language: LM.dtLanguage,
    columns: [
      { data: 'start', render: show(LM.fmtDate), className: 'text-nowrap' },
      { data: 'service', render: show(LM.esc) },
      { data: 'score', render: show((d) => d.toFixed(3)) },
      { data: 'reason', render: show(LM.esc) },
      { data: 'count', render: show(LM.fmtNumber) },
      { data: 'error_rate', render: show((d) => (d * 100).toFixed(1) + ' %') },
      { data: 'p95_ms', render: show(LM.fmtNumber) },
      { data: null, orderable: false, className: 'text-end', render: (d, t, row) => link(row) },
    ],
  });
  async function load() {
    try {
      const r = await LM.api('/api/v1/anomalies');
      $('summary').textContent = r.run
        ? `Dernière analyse : ${new Date(r.run.run_at).toLocaleString('fr-FR')} — ${r.run.anomalies} tranches anormales sur ${r.run.windows}.`
        : "Aucune analyse pour le moment : déposez des logs puis cliquez sur « Relancer l'analyse ».";
      table.clear().rows.add(r.items).draw();
    } catch (e) { LM.showAlert('danger', e.message); }
  }
  $('btn-run').addEventListener('click', async () => {
    $('btn-run').disabled = true;
    try { await LM.api('/api/v1/anomalies/run', { method: 'POST' }); await load(); }
    catch (e) { LM.showAlert('warning', e.message, 8000); }
    $('btn-run').disabled = false;
  });
  load();
})();
