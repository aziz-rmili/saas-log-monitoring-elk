"""Interface web : pages, ressources statiques, export CSV, historique sans doublon."""
import re

import pytest

import config
from services import clients

PAGES = [
    ("/", "Tableau de bord"),
    ("/upload", "Déposer un fichier de logs"),
    ("/search", "Rechercher dans les logs"),
    ("/results", "Résultats de la recherche"),
    ("/history", "Historique des recherches"),
    ("/kibana", "Dashboard Kibana"),
    ("/alerts", "Alertes"),
    ("/anomalies", "Détection d"),
]


@pytest.mark.parametrize("path,title", PAGES)
def test_chaque_page_s_affiche_avec_la_navigation(client, path, title):
    resp = client.get(path)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert title in html
    for link in ("/upload", "/search", "/history", "/kibana"):
        assert f'href="{link}"' in html


@pytest.mark.parametrize("path,_", PAGES)
def test_les_pages_ne_dependent_pas_des_services(monkeypatch, client, path, _):
    """Les pages sont du HTML statique : les données sont chargées ensuite par JavaScript."""
    def boom():
        raise AssertionError("une page ne doit pas interroger un service")
    for name in ("get_es", "get_mongo", "get_redis"):
        monkeypatch.setattr(clients, name, boom)
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path,_", PAGES)
def test_toutes_les_ressources_statiques_existent(client, path, _):
    """CSS et JavaScript référencés par une page doivent être servis (bibliothèques copiées localement)."""
    html = client.get(path).get_data(as_text=True)
    assets = re.findall(r'(?:src|href)="(/static/[^"]+)"', html)
    assert assets, "aucune ressource statique trouvée"
    for url in assets:
        assert client.get(url).status_code == 200, f"{url} introuvable"


def test_aucune_ressource_externe(client):
    for path, _ in PAGES:
        html = client.get(path).get_data(as_text=True)
        assert not re.search(r'(?:src|href)="https?://(?!localhost)', html), f"ressource externe dans {path}"


def test_page_404_personnalisee(client):
    resp = client.get("/page-inexistante")
    assert resp.status_code == 404
    assert "Page introuvable" in resp.get_data(as_text=True)


def test_kibana_iframe_par_defaut_et_dashboard_precis(client, monkeypatch):
    html = client.get("/kibana").get_data(as_text=True)
    assert 'src="http://localhost:5601/app/dashboards"' in html
    monkeypatch.setattr(config, "KIBANA_DASHBOARD_PATH", "/app/dashboards#/view/abc123")
    html = client.get("/kibana").get_data(as_text=True)
    assert 'src="http://localhost:5601/app/dashboards#/view/abc123?embed=true"' in html


# ---------- export CSV ----------

def _log(**over):
    src = {"@timestamp": "2026-11-07T10:30:00.000Z", "level": "ERROR", "service": "billing", "endpoint": "/api/v1/invoices",
           "http_status": 500, "response_time_ms": 3250.5, "user_id": "user_1", "client_ip": "1.2.3.4",
           "message": "Database connection timeout", "source_file": "f.csv"}
    src.update(over)
    return {"_id": "x1", "_index": "logs-2026.11.07", "_source": src}


def test_export_csv(client, es):
    es.total = 2
    es.hits = [_log(), _log(message="Réponse lente, très lente")]
    resp = client.get("/api/v1/logs/export?level=ERROR&service=billing&q=timeout")
    assert resp.status_code == 200
    assert resp.mimetype == "text/csv"
    assert "attachment" in resp.headers["Content-Disposition"] and ".csv" in resp.headers["Content-Disposition"]
    assert resp.headers["X-Exported-Rows"] == "2" and resp.headers["X-Total-Results"] == "2"
    text = resp.get_data(as_text=True)
    assert text.startswith("﻿@timestamp,level,service,endpoint,http_status,response_time_ms,user_id,client_ip,message\n")
    lines = text.strip().split("\n")
    assert len(lines) == 3
    assert lines[1] == "2026-11-07T10:30:00.000Z,ERROR,billing,/api/v1/invoices,500,3250.5,user_1,1.2.3.4,Database connection timeout"
    assert '"Réponse lente, très lente"' in lines[2]          # virgule dans un message : cellule entre guillemets


def test_export_reprend_les_filtres_et_limite_le_nombre_de_lignes(client, es):
    client.get("/api/v1/logs/export?level=ERROR,CRITICAL&service=billing&from=2026-11-01&page=3&size=5")
    kwargs = es.search_calls()[0]
    assert kwargs["size"] == config.EXPORT_MAX_ROWS and kwargs["from_"] == 0     # page et size de l'URL ignorés
    flat = str(kwargs["query"])
    assert "ERROR" in flat and "CRITICAL" in flat and "billing" in flat and "2026-11-01" in flat


def test_export_neutralise_les_formules_excel(client, es):
    es.total = 4
    es.hits = [_log(message='=HYPERLINK("http://x")'), _log(message="+1"), _log(message="-2"), _log(message="@SUM(A1)")]
    lines = client.get("/api/v1/logs/export").get_data(as_text=True).strip().split("\n")[1:]
    assert lines[0].endswith(',"\'=HYPERLINK(""http://x"")"')      # apostrophe devant, guillemets doublés par le format CSV
    assert lines[1].endswith(",'+1")
    assert lines[2].endswith(",'-2")
    assert lines[3].endswith(",'@SUM(A1)")


def test_export_valeur_absente_donne_cellule_vide(client, es):
    es.total = 1
    es.hits = [_log(http_status=None, client_ip=None)]
    row = client.get("/api/v1/logs/export").get_data(as_text=True).strip().split("\n")[1]
    assert row == "2026-11-07T10:30:00.000Z,ERROR,billing,/api/v1/invoices,,3250.5,user_1,,Database connection timeout"


def test_export_parametre_invalide(client):
    resp = client.get("/api/v1/logs/export?level=FATAL")
    assert resp.status_code == 400 and "Niveau" in resp.get_json()["error"]


def test_export_n_est_pas_enregistre_dans_l_historique(client, es, db):
    client.get("/api/v1/logs/export?q=timeout")
    assert db.searches.count_documents({}) == 0


def test_export_service_indisponible(client, monkeypatch):
    from elastic_transport import ConnectionError as ESConnectionError

    class Broken:
        def search(self, **kwargs):
            raise ESConnectionError("down")
    monkeypatch.setattr(clients, "get_es", lambda: Broken())
    assert client.get("/api/v1/logs/export").status_code == 503


def test_route_export_ne_masque_pas_le_detail_d_un_log(client, es):
    es.hits = [{"_id": "export", "_index": "logs-2026.11.07", "_source": {"level": "INFO"}}]
    assert client.get("/api/v1/logs/export").status_code == 200       # l'export, pas le log « export »


# ---------- historique ----------

def test_meme_recherche_repetee_une_seule_fois_dans_l_historique(client, es, db):
    """Trier ou changer de page dans l'interface relance la requête : pas de doublon dans l'historique."""
    for sort in ("level", "service", "@timestamp"):
        client.get(f"/api/v1/logs?q=timeout&level=ERROR&sort={sort}")
    assert db.searches.count_documents({}) == 1
    client.get("/api/v1/logs?q=timeout&level=CRITICAL")                  # autre critère : nouvelle entrée
    assert db.searches.count_documents({}) == 2


def test_recherche_identique_apres_le_delai_est_reenregistree(client, es, db, monkeypatch):
    from datetime import timedelta
    from routes.api import _utcnow
    client.get("/api/v1/logs?q=timeout")
    db.searches.update_many({}, {"$set": {"searched_at": _utcnow() - timedelta(seconds=config.SEARCH_HISTORY_DEDUP_SECONDS + 5)}})
    client.get("/api/v1/logs?q=timeout&sort=level")
    assert db.searches.count_documents({}) == 2


def test_stats_donne_les_services(client, es):
    es.total = 10
    es.aggregations = {"by_service": {"buckets": [{"key": "billing", "doc_count": 6}, {"key": "search", "doc_count": 4}]}}
    assert client.get("/api/v1/stats").get_json()["by_service"] == {"billing": 6, "search": 4}
