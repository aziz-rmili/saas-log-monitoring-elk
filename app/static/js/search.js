/* Page de recherche : texte libre, listes de filtres à cocher, périodes rapides, dernières recherches. */
(function () {
  const $ = (id) => document.getElementById(id);
  const form = $('search-form');
  const LISTS = ['service', 'endpoint', 'http_status', 'file'];
  const qs = new URLSearchParams(location.search);   // pré-remplissage depuis « Modifier la recherche »
  const selected = (name) => (qs.get(name) || '').split(',').filter(Boolean);

  ['q', 'from', 'to'].forEach((name) => { if (qs.get(name)) form.elements[name].value = qs.get(name); });
  if (qs.get('mode') === 'any') $('mode-any').checked = true;
  selected('level').forEach((lvl) => {
    const box = $('lvl-' + lvl.trim().toUpperCase());
    if (box) box.checked = true;
  });

  const menu = (name) => form.querySelector(`[data-filter="${name}"]`);
  const checked = (name) => [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((c) => c.value);

  function updateLabel(name) {
    const values = checked(name);
    $('btn-' + name).textContent = !values.length ? 'Tous' : values.length === 1 ? values[0] : `${values.length} choisis`;
  }

  function fill(name, items) {
    const wanted = selected(name);
    menu(name).innerHTML = items.length ? items.map((item, i) => {
      const value = String(item.value ?? item), label = String(item.label ?? item);
      return `<div class="form-check">
        <input class="form-check-input" type="checkbox" name="${name}" id="${name}-${i}" value="${LM.esc(value)}" ${wanted.includes(value) ? 'checked' : ''}>
        <label class="form-check-label text-nowrap" for="${name}-${i}">${LM.esc(label)}</label></div>`;
    }).join('') : '<span class="text-muted small">Aucune valeur : déposez un fichier.</span>';
    updateLabel(name);
  }

  LM.api('/api/v1/filters')
    .then((values) => LISTS.forEach((name) => fill(name, values[name] || [])))
    .catch(() => LISTS.forEach((name) => { menu(name).innerHTML = '<span class="text-muted small">Liste indisponible.</span>'; }));

  form.addEventListener('change', (e) => { if (LISTS.includes(e.target.name)) updateLabel(e.target.name); });

  // périodes rapides : remplissent les deux dates
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  form.querySelectorAll('[data-days]').forEach((btn) => btn.addEventListener('click', () => {
    const to = new Date(), from = new Date();
    from.setDate(from.getDate() - (Number(btn.dataset.days) - 1));
    form.elements.from.value = iso(from);
    form.elements.to.value = iso(to);
  }));

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const from = form.elements.from.value, to = form.elements.to.value;
    if (from && to && from > to) {
      LM.showAlert('warning', 'La date de début doit être antérieure à la date de fin.', 6000);
      return;
    }
    const params = new URLSearchParams();
    ['q', 'from', 'to'].forEach((name) => { const v = form.elements[name].value.trim(); if (v) params.set(name, v); });
    if ($('mode-any').checked && params.has('q')) params.set('mode', 'any');
    ['level', ...LISTS].forEach((name) => { const v = checked(name); if (v.length) params.set(name, v.join(',')); });
    $('search-spinner').classList.remove('d-none');
    $('btn-search').disabled = true;
    location.href = '/results' + (params.toString() ? '?' + params.toString() : '');
  });

  $('btn-reset').addEventListener('click', (e) => {
    e.preventDefault();
    ['q', 'from', 'to'].forEach((name) => { form.elements[name].value = ''; });
    form.querySelectorAll('input[type=checkbox]').forEach((c) => { c.checked = false; });
    $('mode-all').checked = true;
    LISTS.forEach(updateLabel);
    history.replaceState(null, '', location.pathname);
  });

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
