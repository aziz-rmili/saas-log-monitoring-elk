/* Page de résultats : tableau DataTables en mode « serveur » (50 logs par page, tri, détails, export CSV). */
(function () {
  const $ = (id) => document.getElementById(id);
  const FILTER_KEYS = ['q', 'mode', 'exact', 'level', 'service', 'endpoint', 'http_status', 'file', 'from', 'to'];
  const SORT_COLUMNS = ['@timestamp', 'level', 'service'];     // colonnes triables (index 0 à 2)
  const MAX_WINDOW = 10000;
  const FIELDS = ['@timestamp', 'level', 'service', 'endpoint', 'http_status', 'response_time_ms', 'user_id', 'client_ip', 'source_file', 'message', 'id', 'index'];
  const LABELS = { '@timestamp': 'Date et heure', level: 'Niveau', service: 'Service', endpoint: 'Endpoint', http_status: 'Code HTTP',
    response_time_ms: 'Temps de réponse (ms)', user_id: 'Utilisateur', client_ip: 'Adresse IP', source_file: 'Fichier source',
    message: 'Message', id: 'Identifiant', index: 'Index' };

  const qs = new URLSearchParams(location.search);
  const filters = new URLSearchParams();
  FILTER_KEYS.forEach((k) => { if (qs.get(k)) filters.set(k, qs.get(k)); });

  // récapitulatif des filtres et liens
  const NAMES = { mode: 'mots', exact: 'sans correction', file: 'fichier', q: 'texte', level: 'niveau', service: 'service', endpoint: 'endpoint', http_status: 'code', from: 'du', to: 'au' };
  $('filter-chips').innerHTML = filters.toString()
    ? [...filters.entries()].map(([k, v]) => `<span class="badge text-bg-light border fs-6 fw-normal">${LM.esc(NAMES[k])} : <strong>${LM.esc(k === 'mode' && v === 'any' ? 'au moins un' : v)}</strong></span>`).join('')
    : '<span class="text-muted">Aucun filtre : tous les logs</span>';
  $('btn-edit').href = '/search' + (filters.toString() ? '?' + filters.toString() : '');

  function updateExportLink(table) {
    const o = table.order()[0] || [0, 'desc'];
    const p = new URLSearchParams(filters);
    p.set('sort', SORT_COLUMNS[o[0]] || '@timestamp');
    p.set('order', o[1]);
    $('btn-export').href = '/api/v1/logs/export?' + p.toString();
  }

  const table = new DataTable('#results-table', {
    serverSide: true,
    processing: true,
    searching: false,
    ordering: true,
    lengthChange: false,
    pageLength: window.APP.pageSize,
    order: [[0, 'desc']],
    language: LM.dtLanguage,
    layout: { topStart: null, topEnd: null, bottomStart: 'info', bottomEnd: 'paging' },
    columns: [
      { data: '@timestamp', render: (d, t) => t === 'display' ? LM.fmtDate(d) : d, className: 'text-nowrap' },
      { data: 'level', render: (d, t) => t === 'display' ? LM.levelBadge(d) : d },
      { data: 'service', render: (d, t) => t === 'display' ? LM.esc(d) : d },
      { data: 'message', orderable: false, render: (d, t) => t === 'display' ? `<div class="msg-cell" title="${LM.esc(d)}">${LM.esc(d)}</div>` : d },
      { data: null, orderable: false, className: 'text-end', defaultContent: '<button type="button" class="btn btn-sm btn-outline-primary btn-details">Détails</button>' },
    ],
    ajax: async (data, callback) => {
      const p = new URLSearchParams(filters);
      const size = data.length;
      p.set('size', size);
      p.set('page', Math.floor(data.start / size) + 1);
      const o = data.order[0] || { column: 0, dir: 'desc' };
      p.set('sort', SORT_COLUMNS[o.column] || '@timestamp');
      p.set('order', o.dir);
      try {
        const r = await LM.api('/api/v1/logs?' + p.toString());
        $('result-summary').innerHTML = `<strong>${LM.fmtNumber(r.total)}</strong> résultat${r.total > 1 ? 's' : ''} · trouvé${r.total > 1 ? 's' : ''} en ${LM.fmtNumber(r.took_ms)} ms${r.cached ? ' (depuis le cache)' : ''}`;
        const note = $('spelling-note');
        note.classList.toggle('d-none', !r.corrected_query);
        if (r.corrected_query) {
          const exact = new URLSearchParams(filters);
          exact.set('exact', '1');
          note.innerHTML = `Résultats pour <strong>${LM.esc(r.corrected_query)}</strong> (orthographe corrigée). `
            + `<a href="/results?${LM.esc(exact.toString())}">Chercher exactement « ${LM.esc(filters.get('q'))} »</a>`;
        }
        $('limit-note').classList.toggle('d-none', r.total <= MAX_WINDOW);
        const total = Math.min(r.total, MAX_WINDOW);
        callback({ draw: data.draw, recordsTotal: total, recordsFiltered: total, data: r.items });
      } catch (e) {
        $('result-summary').textContent = 'La recherche a échoué.';
        LM.showAlert('danger', e.message);
        callback({ draw: data.draw, recordsTotal: 0, recordsFiltered: 0, data: [] });
      }
    },
  });

  table.on('order.dt', () => updateExportLink(table));
  updateExportLink(table);

  // fenêtre « Détails »
  const modal = new bootstrap.Modal($('log-modal'));
  $('results-table').addEventListener('click', (e) => {
    const btn = e.target.closest('.btn-details');
    if (!btn) return;
    const log = table.row(btn.closest('tr')).data();
    const extra = Object.keys(log).filter((k) => !FIELDS.includes(k));
    $('log-modal-body').innerHTML = FIELDS.concat(extra).filter((k) => k in log).map((k) => `
      <tr><th class="w-25 text-muted fw-normal">${LM.esc(LABELS[k] || k)}</th>
          <td>${k === 'level' ? LM.levelBadge(log[k]) : k === '@timestamp' ? LM.esc(LM.fmtDate(log[k])) + ` <span class="text-muted small">(${LM.esc(log[k])})</span>` : LM.esc(log[k])}</td></tr>`).join('');
    $('log-modal-json').href = '/api/v1/logs/' + encodeURIComponent(log.id);
    modal.show();
  });
})();
