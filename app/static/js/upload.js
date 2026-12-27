/* Page d'upload : glisser-déposer, validation côté client, aperçu (dry_run), progression, liste des fichiers. */
(function () {
  const $ = (id) => document.getElementById(id);
  const MAX_BYTES = window.APP.maxUploadMb * 1024 * 1024;
  const PREVIEW_COLUMNS = ['@timestamp', 'level', 'service', 'endpoint', 'http_status', 'response_time_ms', 'user_id', 'client_ip', 'message'];
  let selected = null;     // fichier choisi
  let verified = false;    // le contrôle à blanc a réussi
  let table = null, pollTimer = null;

  // ---------- messages ----------
  function setStatus(html, type) {
    $('verify-status').innerHTML = html ? `<div class="alert alert-${type} mb-0">${html}</div>` : '';
  }
  const errorHtml = (message, details) => {
    const list = (details || []).map((d) => `<li>${LM.esc(d)}</li>`).join('');
    return `<strong>${LM.esc(message)}</strong>${list ? `<ul class="mb-0 mt-1">${list}</ul>` : ''}`;
  };

  function resetSelection() {
    selected = null; verified = false;
    $('file-input').value = '';
    $('file-info').classList.add('d-none');
    $('btn-send').disabled = true;
    $('progress-wrap').classList.add('d-none');
    $('preview-card').classList.add('d-none');
    setStatus('', '');
  }

  // ---------- choix du fichier et validation côté client ----------
  function clientCheck(file) {
    const ext = (file.name.split('.').pop() || '').toLowerCase();
    if (!['csv', 'xlsx', 'json'].includes(ext)) return 'Format non accepté : seuls les fichiers CSV, Excel (.xlsx) et JSON sont acceptés.';
    const chosen = $('file-type').value;
    if (chosen !== 'auto' && chosen !== ext) return `Le fichier est un .${ext} mais le type choisi est ${chosen.toUpperCase()}.`;
    if (file.size === 0) return 'Le fichier est vide.';
    if (file.size > MAX_BYTES) return `Fichier trop volumineux : ${LM.fmtSize(file.size)} (maximum ${window.APP.maxUploadMb} Mo).`;
    return null;
  }

  async function chooseFile(file) {
    resetSelection();
    if (!file) return;
    $('file-name').textContent = file.name;
    $('file-size').textContent = `(${LM.fmtSize(file.size)})`;
    $('file-info').classList.remove('d-none');
    const problem = clientCheck(file);
    if (problem) { setStatus(LM.esc(problem), 'danger'); return; }
    selected = file;
    await verify();
  }

  function renderPreview(rows) {
    if (!rows.length) { $('preview-card').classList.add('d-none'); return; }
    const extra = [...new Set(rows.flatMap(Object.keys))].filter((k) => !PREVIEW_COLUMNS.includes(k));
    const cols = PREVIEW_COLUMNS.filter((c) => rows.some((r) => c in r)).concat(extra);
    $('preview-table').innerHTML =
      `<thead><tr>${cols.map((c) => `<th>${LM.esc(c)}</th>`).join('')}</tr></thead>` +
      `<tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td>${LM.esc(r[c])}</td>`).join('')}</tr>`).join('')}</tbody>`;
    $('preview-card').classList.remove('d-none');
  }

  // Envoi avec XMLHttpRequest : seul moyen d'obtenir la progression de l'envoi
  function post(form, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', '/api/v1/files');
      xhr.responseType = 'json';
      if (onProgress) xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100)); };
      xhr.onload = () => resolve({ status: xhr.status, body: xhr.response });
      xhr.onerror = () => reject(new Error("Le serveur ne répond pas. Vérifiez que l'application est démarrée."));
      xhr.send(form);
    });
  }

  async function verify() {
    setStatus('<span class="spinner-border spinner-border-sm" aria-hidden="true"></span> Contrôle du fichier en cours…', 'info');
    const form = new FormData();
    form.append('file', selected);
    form.append('dry_run', 'true');
    try {
      const { status, body } = await post(form);
      if (status === 200 && body && body.valid) {
        verified = true;
        setStatus(`Fichier valide : <strong>${LM.fmtNumber(body.nb_lines)}</strong> logs détectés. Vérifiez l'aperçu puis envoyez.`, 'success');
        renderPreview(body.preview || []);
        $('btn-send').disabled = false;
      } else {
        setStatus(errorHtml((body && body.error) || `Erreur ${status}`, body && body.details), 'danger');
      }
    } catch (e) {
      setStatus(LM.esc(e.message), 'danger');
    }
  }

  async function send() {
    if (!selected || !verified) return;
    $('btn-send').disabled = true;
    const wrap = $('progress-wrap'), bar = $('progress-bar');
    wrap.classList.remove('d-none');
    const setProgress = (p) => { bar.style.width = p + '%'; bar.textContent = p + ' %'; wrap.firstElementChild.setAttribute('aria-valuenow', p); };
    setProgress(0);
    const form = new FormData();
    form.append('file', selected);
    try {
      const { status, body } = await post(form, setProgress);
      if (status === 201) {
        setProgress(100);
        const f = body.file;
        LM.showAlert('success', `« ${f.filename} » reçu (${LM.fmtNumber(f.nb_lines)} logs). Logstash l'indexe maintenant : le statut passera à « Indexé ».`);
        resetSelection();
        await loadFiles();
      } else {
        wrap.classList.add('d-none');
        setStatus(errorHtml((body && body.error) || `Erreur ${status}`, body && body.details), 'danger');
        $('btn-send').disabled = false;
      }
    } catch (e) {
      wrap.classList.add('d-none');
      setStatus(LM.esc(e.message), 'danger');
      $('btn-send').disabled = false;
    }
  }

  // ---------- liste des fichiers ----------
  function initTable() {
    // filtres personnalisés : statut et date de dépôt
    DataTable.ext.search.push((settings, data, index, row) => {
      if (settings.nTable.id !== 'files-table') return true;
      const status = $('filter-status').value;
      if (status && row.status !== status) return false;
      const from = $('filter-date').value;
      if (from && row.uploaded_at && new Date(row.uploaded_at) < new Date(from + 'T00:00:00')) return false;
      return true;
    });
    table = new DataTable('#files-table', {
      data: [],
      order: [[1, 'desc']],
      pageLength: 10,
      language: LM.dtLanguage,
      columns: [
        { data: 'filename', render: (d, t, row) => t === 'display' ? `<span title="${LM.esc(row.stored_name)}">${LM.esc(d)}</span>` : d },
        { data: 'uploaded_at', render: (d, t) => t === 'display' ? LM.fmtDate(d) : d },
        { data: 'size_mb', render: (d, t) => t === 'display' ? `${Number(d).toLocaleString('fr-FR')} Mo` : d },
        { data: 'type', render: (d, t) => t === 'display' ? LM.esc(String(d).toUpperCase()) : d },
        { data: 'status', render: (d, t) => t === 'display' ? LM.statusBadge(d) : d },
        { data: 'nb_logs', render: (d, t, row) => t === 'display' ? `${LM.fmtNumber(d)} / ${LM.fmtNumber(row.nb_lines)}` : d },
      ],
    });
    $('filter-status').addEventListener('change', () => table.draw());
    $('filter-date').addEventListener('change', () => table.draw());
  }

  async function loadFiles() {
    clearTimeout(pollTimer);
    try {
      const r = await LM.api('/api/v1/files');
      table.clear().rows.add(r.items).draw(false);
      // tant qu'un fichier est « en attente », on revérifie toutes les 8 secondes
      if (r.items.some((f) => f.status === 'en_attente')) pollTimer = setTimeout(loadFiles, 8000);
    } catch (e) {
      LM.showAlert('danger', 'Liste des fichiers indisponible : ' + e.message, 6000);
    }
  }

  // ---------- événements ----------
  const dz = $('dropzone');
  dz.addEventListener('click', () => $('file-input').click());
  dz.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('file-input').click(); } });
  ['dragenter', 'dragover'].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add('dragover'); }));
  ['dragleave', 'drop'].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove('dragover'); }));
  dz.addEventListener('drop', (e) => { if (e.dataTransfer.files.length) chooseFile(e.dataTransfer.files[0]); });
  $('file-input').addEventListener('change', (e) => chooseFile(e.target.files[0]));
  $('btn-clear').addEventListener('click', resetSelection);
  $('btn-send').addEventListener('click', send);
  $('file-type').addEventListener('change', () => {
    const type = $('file-type').value;
    $('file-input').accept = type === 'auto' ? '.csv,.xlsx,.json' : '.' + type;
    if (selected) chooseFile(selected);
  });

  initTable();
  loadFiles();
})();
