/* Page d'historique : recherches enregistrées dans MongoDB. */
(function () {
  const table = new DataTable('#history-table', {
    data: [],
    order: [[0, 'desc']],
    pageLength: 10,
    language: LM.dtLanguage,
    columns: [
      { data: 'searched_at', render: (d, t) => t === 'display' ? LM.fmtDate(d) : d, className: 'text-nowrap' },
      { data: 'query', render: (d, t) => t === 'display' ? (d ? LM.esc(d) : '<span class="text-muted">—</span>') : d },
      { data: null, orderable: false, render: (d, t, row) => t === 'display' ? LM.filterBadges(row) : '' },
      { data: 'results', render: (d, t) => t === 'display' ? LM.fmtNumber(d) : d },
      { data: null, orderable: false, className: 'text-end',
        render: (d, t, row) => `<a class="btn btn-sm btn-outline-primary" href="${LM.esc(LM.searchUrl(row))}">Relancer</a>` },
    ],
  });
  LM.api('/api/v1/searches?limit=100')
    .then((r) => table.clear().rows.add(r.items).draw())
    .catch((e) => LM.showAlert('danger', 'Historique indisponible : ' + e.message));
})();
