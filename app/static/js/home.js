/* Page d'accueil : indicateurs, graphiques, derniers logs, état des services. */
(function () {
  const LEVEL_COLORS = { DEBUG: '#94a3b8', INFO: '#38a3d8', WARNING: '#f2b134', ERROR: '#d64545', CRITICAL: '#6d1f5c' };
  const LEVEL_ORDER = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'];
  const $ = (id) => document.getElementById(id);
  let timeline = null, levels = null, busy = false;

  function setKpis(text) {
    ['kpi-total', 'kpi-24h', 'kpi-errors', 'kpi-files'].forEach((id) => { $(id).textContent = text; });
  }

  function drawCharts(stats) {
    const days = stats.timeline || [];
    const labels = days.map((d) => new Date(d.date + 'T00:00:00').toLocaleDateString('fr-FR', { day: '2-digit', month: 'short' }));
    const counts = days.map((d) => d.count);
    if (!timeline) {
      timeline = new Chart($('chart-timeline'), {
        type: 'line',
        data: { labels, datasets: [{ label: 'Logs', data: counts, borderColor: '#1f3a5f', backgroundColor: 'rgba(31,58,95,.12)', fill: true, tension: .25, pointRadius: 3 }] },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } },
      });
    } else {
      timeline.data.labels = labels; timeline.data.datasets[0].data = counts; timeline.update();
    }

    const byLevel = stats.by_level || {};
    const names = LEVEL_ORDER.filter((l) => byLevel[l] !== undefined);
    const values = names.map((l) => byLevel[l]);
    const colors = names.map((l) => LEVEL_COLORS[l]);
    if (!levels) {
      levels = new Chart($('chart-levels'), {
        type: 'doughnut',
        data: { labels: names, datasets: [{ data: values, backgroundColor: colors }] },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } } },
      });
    } else {
      levels.data.labels = names; levels.data.datasets[0].data = values; levels.data.datasets[0].backgroundColor = colors; levels.update();
    }
  }

  async function loadStats() {
    try {
      const s = await LM.api('/api/v1/stats');
      $('kpi-total').textContent = LM.fmtNumber(s.total_logs);
      $('kpi-24h').textContent = LM.fmtNumber(s.last_24h);
      $('kpi-errors').textContent = LM.fmtNumber(s.errors);
      $('kpi-files').textContent = LM.fmtNumber(s.files);
      const rate = s.total_logs ? ((s.errors / s.total_logs) * 100).toFixed(1).replace('.', ',') : '0';
      $('kpi-errors-sub').textContent = `${rate} % des logs`;
      drawCharts(s);
      return true;
    } catch (e) {
      setKpis('—');
      LM.showAlert('danger', 'Statistiques indisponibles : ' + e.message, 6000);
      return false;
    }
  }

  async function loadRecent() {
    const tbody = document.querySelector('#recent-table tbody');
    try {
      const r = await LM.api('/api/v1/logs?size=10');
      if (!r.items.length) {
        tbody.innerHTML = '<tr><td colspan="4" class="text-center text-muted py-3">Aucun log pour le moment. <a href="/upload">Déposez un fichier</a>.</td></tr>';
        return;
      }
      tbody.innerHTML = r.items.map((l) => `
        <tr>
          <td class="text-nowrap">${LM.fmtDate(l['@timestamp'])}</td>
          <td>${LM.levelBadge(l.level)}</td>
          <td>${LM.esc(l.service)}</td>
          <td class="msg-cell" title="${LM.esc(l.message)}">${LM.esc(l.message)}</td>
        </tr>`).join('');
    } catch (e) {
      tbody.innerHTML = `<tr><td colspan="4" class="text-center text-danger py-3">${LM.esc(e.message)}</td></tr>`;
    }
  }

  async function loadHealth() {
    const list = $('health-list');
    try {
      const resp = await fetch('/health');
      const h = await resp.json();
      list.innerHTML = Object.entries(h.services).map(([name, s]) => `
        <li class="list-group-item d-flex justify-content-between align-items-center">
          <span>${LM.esc(name)}</span>
          <span class="badge ${s.ok ? 'text-bg-success' : 'text-bg-danger'}">${s.ok ? 'OK' : 'Indisponible'}</span>
        </li>`).join('');
    } catch (e) {
      list.innerHTML = '<li class="list-group-item text-danger">État inconnu</li>';
    }
  }

  async function refresh() {
    if (busy) return;           // une actualisation à la fois (machine lente)
    busy = true;
    await Promise.all([loadStats(), loadRecent(), loadHealth()]);
    $('last-update').textContent = 'Mis à jour à ' + new Date().toLocaleTimeString('fr-FR');
    busy = false;
  }

  refresh();
  setInterval(() => { if ($('auto-refresh').checked && !document.hidden) refresh(); }, 30000);
})();
