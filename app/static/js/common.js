/* Fonctions communes à toutes les pages (échappement HTML, appels API, messages, formats). */
(function () {
  const LEVEL_CLASS = {
    DEBUG: 'text-bg-secondary', INFO: 'text-bg-info', WARNING: 'text-bg-warning',
    ERROR: 'text-bg-danger', CRITICAL: 'badge-critical',
  };
  const STATUS_LABEL = { en_attente: 'En attente', 'indexé': 'Indexé', erreur: 'Erreur' };
  const STATUS_CLASS = { en_attente: 'text-bg-warning', 'indexé': 'text-bg-success', erreur: 'text-bg-danger' };

  const LM = {
    /** Échappe le texte avant de l'insérer dans du HTML (les logs peuvent contenir n'importe quoi). */
    esc(value) {
      return String(value ?? '').replace(/[&<>"']/g, (c) =>
        ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    },

    /** Taille lisible : Ko en dessous d'1 Mo, sinon Mo. */
    fmtSize(bytes) {
      return bytes < 1048576 ? (bytes / 1024).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) + ' Ko'
                             : (bytes / 1048576).toLocaleString('fr-FR', { maximumFractionDigits: 2 }) + ' Mo';
    },

    fmtNumber(n) {
      return n === null || n === undefined ? '—' : Number(n).toLocaleString('fr-FR');
    },

    fmtDate(iso) {
      if (!iso) return '—';
      const d = new Date(iso);
      return isNaN(d) ? LM.esc(iso) : d.toLocaleString('fr-FR');
    },

    levelBadge(level) {
      return `<span class="badge ${LEVEL_CLASS[level] || 'text-bg-light'}">${LM.esc(level)}</span>`;
    },

    statusBadge(status) {
      return `<span class="badge ${STATUS_CLASS[status] || 'text-bg-light'}">${LM.esc(STATUS_LABEL[status] || status)}</span>`;
    },

    /** Appel JSON vers l'API ; en cas d'erreur, lève une Error avec le message renvoyé par le serveur. */
    async api(url, options) {
      let resp;
      try {
        resp = await fetch(url, options);
      } catch (e) {
        throw new Error("Le serveur ne répond pas. Vérifiez que l'application est démarrée.");
      }
      let data = null;
      try { data = await resp.json(); } catch (e) { /* réponse sans JSON */ }
      if (!resp.ok) {
        const err = new Error((data && data.error) || `Erreur ${resp.status}`);
        err.status = resp.status;
        err.details = (data && data.details) || [];
        throw err;
      }
      return data;
    },

    /** Message en haut de page (succès, erreur, avertissement). */
    showAlert(type, message, timeoutMs) {
      const box = document.getElementById('alerts');
      if (!box) return;
      const el = document.createElement('div');
      el.className = `alert alert-${type} alert-dismissible fade show`;
      el.setAttribute('role', 'alert');
      el.innerHTML = '<span></span><button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Fermer"></button>';
      el.firstChild.textContent = message;
      box.appendChild(el);
      const delay = timeoutMs === undefined ? (type === 'success' || type === 'info' ? 8000 : 0) : timeoutMs;
      if (delay) setTimeout(() => bootstrap.Alert.getOrCreateInstance(el).close(), delay);
    },

    /** Adresse de la page de résultats correspondant à une recherche de l'historique. */
    searchUrl(entry) {
      const p = new URLSearchParams();
      const f = entry.filters || {};
      if (entry.query) p.set('q', entry.query);
      if (f.level && f.level.length) p.set('level', f.level.join(','));
      if (f.service && f.service.length) p.set('service', f.service.join(','));
      if (f.endpoint && f.endpoint.length) p.set('endpoint', f.endpoint.join(','));
      const codes = [].concat(f.http_status || []);
      if (codes.length) p.set('http_status', codes.join(','));
      if (f.file && f.file.length) p.set('file', f.file.join(','));
      if (f.mode === 'any') p.set('mode', 'any');
      if (f.from) p.set('from', f.from);
      if (f.to) p.set('to', f.to);
      return '/results?' + p.toString();
    },

    /** Petits badges décrivant les filtres d'une recherche. */
    filterBadges(entry) {
      const f = entry.filters || {};
      const out = [];
      const add = (label, value) => out.push(
        `<span class="badge text-bg-light border">${LM.esc(label)} : ${LM.esc(value)}</span>`);
      if (f.level && f.level.length) add('niveau', f.level.join(', '));
      if (f.service && f.service.length) add('service', f.service.join(', '));
      if (f.endpoint && f.endpoint.length) add('endpoint', f.endpoint.join(', '));
      const codes = [].concat(f.http_status || []);
      if (codes.length) add('code', codes.join(', '));
      if (f.file && f.file.length) add('fichier', f.file.join(', '));
      if (f.from) add('du', f.from);
      if (f.to) add('au', f.to);
      return out.join(' ') || '<span class="text-muted">—</span>';
    },

    dtLanguage: {
      processing: '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span> Chargement…',
      emptyTable: 'Aucune donnée à afficher',
      zeroRecords: 'Aucun résultat',
      info: 'Lignes _START_ à _END_ sur _TOTAL_',
      infoEmpty: 'Aucune ligne',
      infoFiltered: '(filtré sur _MAX_)',
      search: 'Rechercher :',
      lengthMenu: '_MENU_ lignes par page',
      paginate: { first: '«', previous: 'Précédent', next: 'Suivant', last: '»' },
      aria: { paginate: { first: 'Première page', previous: 'Page précédente', next: 'Page suivante', last: 'Dernière page' } },
      thousands: '\u202f',
      decimal: ',',
    },
  };
  window.LM = LM;
})();
