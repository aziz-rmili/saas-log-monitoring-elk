/* Page de recherche : formulaire de filtres, dernières recherches. */
(function () {
  const $ = (id) => document.getElementById(id);
  const form = $('search-form');
  const TEXT_FIELDS = ['q', 'service', 'endpoint', 'http_status', 'from', 'to'];

  // pré-remplissage quand on revient depuis la page de résultats (« Modifier la recherche »)
  const qs = new URLSearchParams(location.search);
  TEXT_FIELDS.forEach((name) => { if (qs.get(name)) form.elements[name].value = qs.get(name); });
  (qs.get('level') || '').split(',').forEach((lvl) => {
    const box = document.getElementById('lvl-' + lvl.trim().toUpperCase());
    if (box) box.checked = true;
  });

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const from = form.elements.from.value, to = form.elements.to.value;
    if (from && to && from > to) {
      LM.showAlert('warning', 'La date de début doit être antérieure à la date de fin.', 6000);
      return;
    }
    const params = new URLSearchParams();
    TEXT_FIELDS.forEach((name) => { const v = form.elements[name].value.trim(); if (v) params.set(name, v); });
    const levels = [...form.querySelectorAll('input[name=level]:checked')].map((c) => c.value);
    if (levels.length) params.set('level', levels.join(','));
    $('search-spinner').classList.remove('d-none');
    $('btn-search').disabled = true;
    location.href = '/results' + (params.toString() ? '?' + params.toString() : '');
  });

  $('btn-reset').addEventListener('click', () => {
    // « reset » du navigateur ne vide pas les valeurs pré-remplies : on le fait explicitement
    TEXT_FIELDS.forEach((name) => { form.elements[name].value = ''; });
    form.querySelectorAll('input[name=level]').forEach((c) => { c.checked = false; });
    history.replaceState(null, '', location.pathname);
  });

  // suggestions de services (les services réellement présents dans les logs)
  LM.api('/api/v1/stats').then((s) => {
    $('services-list').innerHTML = Object.keys(s.by_service || {}).sort()
      .map((name) => `<option value="${LM.esc(name)}"></option>`).join('');
  }).catch(() => { /* facultatif : la saisie libre reste possible */ });

  LM.api('/api/v1/searches?limit=5').then((r) => {
    const box = $('recent-searches');
    if (!r.items.length) { box.innerHTML = '<div class="list-group-item text-muted small">Aucune recherche pour le moment.</div>'; return; }
    box.innerHTML = r.items.map((s) => `
      <a class="list-group-item list-group-item-action" href="${LM.esc(LM.searchUrl(s))}">
        <div class="d-flex justify-content-between gap-2">
          <span class="fw-semibold text-truncate">${s.query ? LM.esc(s.query) : '<span class="text-muted fw-normal">(filtres seuls)</span>'}</span>
          <span class="small text-muted text-nowrap">${LM.fmtNumber(s.results)} rés.</span>
        </div>
        <div class="mt-1">${LM.filterBadges(s)}</div>
      </a>`).join('');
  }).catch(() => { $('recent-searches').innerHTML = '<div class="list-group-item text-muted small">Historique indisponible.</div>'; });
})();
