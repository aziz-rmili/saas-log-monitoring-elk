import io
from datetime import datetime, timedelta, timezone

import pytest


def post_file(client, name, content, **extra):
    data = {"file": (io.BytesIO(content.encode("utf-8")), name), **extra}
    return client.post("/api/v1/files", data=data, content_type="multipart/form-data")


# ---------- upload ----------

def test_upload_csv_valide(client, db, upload_dir, csv_ok):
    resp = post_file(client, "access log.csv", csv_ok)
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["file"]["status"] == "en_attente"
    assert body["file"]["nb_lines"] == 2 and body["file"]["type"] == "csv"
    assert len(body["preview"]) == 2

    stored = body["file"]["stored_name"]
    assert stored.endswith("_access_log.csv")                       # nom nettoyé + préfixe unique
    assert (upload_dir / stored).exists()                           # fichier visible par Logstash
    assert not list(upload_dir.glob("*.part"))                      # pas de fichier temporaire
    assert db.files.count_documents({}) == 1


def test_upload_ajoute_le_retour_a_la_ligne_final(client, upload_dir, csv_ok, json_ok):
    """Sans retour à la ligne final, Logstash n'indexerait jamais la dernière ligne."""
    for name, content in (("a.csv", csv_ok.rstrip("\n")), ("b.json", json_ok.rstrip("\n"))):
        stored = post_file(client, name, content).get_json()["file"]["stored_name"]
        data = (upload_dir / stored).read_bytes()
        assert data.endswith(b"\n") and not data.endswith(b"\n\n")


def test_upload_json_valide(client, db, upload_dir, json_ok):
    resp = post_file(client, "logs.json", json_ok)
    assert resp.status_code == 201
    assert resp.get_json()["file"]["type"] == "json"


def test_upload_invalide_refuse_sans_laisser_de_trace(client, db, upload_dir):
    resp = post_file(client, "bad.csv", "a,b\n1,2\n")
    assert resp.status_code == 400
    assert "En-tête" in resp.get_json()["error"]
    assert list(upload_dir.iterdir()) == []                         # rien dans uploads/
    assert db.files.count_documents({}) == 0                        # rien dans MongoDB


def test_upload_extension_refusee(client, upload_dir):
    resp = post_file(client, "notes.txt", "hello")
    assert resp.status_code == 400
    assert "Extension" in resp.get_json()["error"]
    assert list(upload_dir.iterdir()) == []


def test_upload_sans_fichier(client):
    assert client.post("/api/v1/files", data={}).status_code == 400


def test_upload_dry_run_valide_sans_enregistrer(client, db, upload_dir, csv_ok):
    resp = post_file(client, "a.csv", csv_ok, dry_run="true")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["valid"] is True and body["nb_lines"] == 2 and len(body["preview"]) == 2
    assert list(upload_dir.iterdir()) == []
    assert db.files.count_documents({}) == 0


def test_upload_trop_volumineux(client):
    client.application.config["MAX_CONTENT_LENGTH"] = 100
    resp = post_file(client, "a.json", "x" * 5000)
    assert resp.status_code == 413
    assert "volumineux" in resp.get_json()["error"]


# ---------- statut des fichiers ----------

def test_statut_passe_a_indexe(client, es, csv_ok):
    post_file(client, "a.csv", csv_ok)
    es.count_value = 2
    items = client.get("/api/v1/files").get_json()["items"]
    assert items[0]["status"] == "indexé" and items[0]["nb_logs"] == 2 and items[0]["indexed_at"]
    # la requête compte les logs de CE fichier
    count_call = [kw for name, kw in es.calls if name == "count"][0]
    assert count_call["query"] == {"term": {"source_file": items[0]["stored_name"]}}


def test_statut_reste_en_attente_pendant_l_indexation(client, es, csv_ok):
    post_file(client, "a.csv", csv_ok)
    es.count_value = 1
    item = client.get("/api/v1/files").get_json()["items"][0]
    assert item["status"] == "en_attente" and item["nb_logs"] == 1


def test_statut_erreur_apres_delai(client, es, db, csv_ok):
    post_file(client, "a.csv", csv_ok)
    two_hours_ago = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
    db.files.update_many({}, {"$set": {"uploaded_at": two_hours_ago}})
    es.count_value = 0
    assert client.get("/api/v1/files").get_json()["items"][0]["status"] == "erreur"


def test_indexation_partielle_passe_en_erreur_apres_delai(client, es, db, csv_ok):
    post_file(client, "a.csv", csv_ok)
    old = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
    db.files.update_many({}, {"$set": {"uploaded_at": old}})
    es.count_value = 1
    item = client.get("/api/v1/files").get_json()["items"][0]
    assert item["status"] == "erreur" and item["nb_logs"] == 1


def test_csv_avec_message_sur_deux_lignes_refuse(client, upload_dir, csv_ok):
    resp = post_file(client, "a.csv", csv_ok.replace("User authenticated", '"User\nauthenticated"'))
    assert resp.status_code == 400 and "retour à la ligne" in resp.get_json()["details"][0]
    assert list(upload_dir.iterdir()) == []


def test_detail_fichier_et_introuvable(client, csv_ok):
    file_id = post_file(client, "a.csv", csv_ok).get_json()["file"]["id"]
    assert client.get(f"/api/v1/files/{file_id}").status_code == 200
    assert client.get("/api/v1/files/000000000000000000000000").status_code == 404
    assert client.get("/api/v1/files/pas-un-id").status_code == 404


# ---------- recherche ----------

def test_recherche_retourne_les_logs(client, es):
    es.total = 1
    es.hits = [{"_id": "x1", "_index": "logs-2026.11.07", "_source": {"level": "ERROR", "message": "Timeout"}}]
    resp = client.get("/api/v1/logs?q=timeout&level=ERROR")
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["total"] == 1 and body["items"][0]["id"] == "x1" and body["cached"] is False


def test_recherche_est_mise_en_cache_redis(client, es):
    client.get("/api/v1/logs?q=timeout")
    second = client.get("/api/v1/logs?q=timeout").get_json()
    assert second["cached"] is True
    assert len(es.search_calls()) == 1                              # Elasticsearch interrogé une seule fois
    client.get("/api/v1/logs?q=autre")
    assert len(es.search_calls()) == 2                              # autre recherche = autre clé de cache


def test_recherche_fonctionne_sans_redis(client, es, monkeypatch):
    from services import clients

    def broken():
        raise ConnectionError("redis down")
    monkeypatch.setattr(clients, "get_redis", broken)
    assert client.get("/api/v1/logs?q=timeout").status_code == 200


def test_recherche_parametre_invalide(client):
    resp = client.get("/api/v1/logs?level=FATAL")
    assert resp.status_code == 400 and "Niveau" in resp.get_json()["error"]


def test_historique_des_recherches(client, db, es):
    es.total = 7
    client.get("/api/v1/logs?q=timeout&level=ERROR")
    client.get("/api/v1/logs")                                       # sans critère : pas enregistrée
    client.get("/api/v1/logs?q=timeout&level=ERROR&page=2")          # page 2 : pas enregistrée
    items = client.get("/api/v1/searches").get_json()["items"]
    assert len(items) == 1
    assert items[0]["query"] == "timeout" and items[0]["filters"]["level"] == ["ERROR"]
    assert items[0]["results"] == 7


def test_historique_limite_invalide(client):
    assert client.get("/api/v1/searches?limit=abc").status_code == 400


def test_detail_d_un_log(client, es):
    es.hits = [{"_id": "x1", "_index": "logs-2026.11.07", "_source": {"level": "INFO"}}]
    resp = client.get("/api/v1/logs/x1")
    assert resp.status_code == 200 and resp.get_json()["id"] == "x1"
    es.hits = []
    assert client.get("/api/v1/logs/inconnu").status_code == 404


# ---------- statistiques et erreurs ----------

def test_stats_avec_nombre_de_fichiers_et_cache(client, es, csv_ok):
    post_file(client, "a.csv", csv_ok)
    es.total = 10
    first = client.get("/api/v1/stats").get_json()
    assert first["total_logs"] == 10 and first["files"] == 1
    client.get("/api/v1/stats")
    assert len(es.search_calls()) == 1                              # 2e appel servi par Redis


def test_route_inconnue_repond_en_json(client):
    resp = client.get("/api/v1/nimporte-quoi")
    assert resp.status_code == 404 and "error" in resp.get_json()


def test_service_indisponible_repond_503(client, monkeypatch):
    from elastic_transport import ConnectionError as ESConnectionError
    from services import clients

    class Broken:
        def search(self, **kwargs):
            raise ESConnectionError("elasticsearch down")
    monkeypatch.setattr(clients, "get_es", lambda: Broken())
    resp = client.get("/api/v1/logs?q=x")
    assert resp.status_code == 503 and "indisponible" in resp.get_json()["error"]


def test_page_d_accueil_et_health_existent_toujours(client):
    assert client.get("/health").status_code in (200, 503)


# ---------- Excel et formats refusés ----------

def _xlsx(rows):
    from openpyxl import Workbook
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _post_bytes(client, name, content, **extra):
    data = {"file": (io.BytesIO(content), name), **extra}
    return client.post("/api/v1/files", data=data, content_type="multipart/form-data")


def test_upload_excel_converti_en_csv(client, upload_dir):
    header = ["@timestamp", "level", "service", "endpoint", "http_status",
              "response_time_ms", "user_id", "client_ip", "message"]
    row = [datetime(2026, 11, 7, 10, 30), "ERROR", "billing", "/x", 500.0, 12.5, "u1", "1.2.3.4", "Timeout"]
    resp = _post_bytes(client, "logs.xlsx", _xlsx([header, row]))
    assert resp.status_code == 201
    stored = resp.get_json()["file"]["stored_name"]
    assert stored.endswith("_logs.csv")
    lines = (upload_dir / stored).read_text(encoding="utf-8").splitlines()
    assert lines[1] == "2026-11-07T10:30:00.000Z,ERROR,billing,/x,500,12.5,u1,1.2.3.4,Timeout"
    assert not list(upload_dir.glob("*.part"))


def test_upload_excel_mauvais_en_tete_ou_illisible(client, upload_dir):
    assert _post_bytes(client, "a.xlsx", _xlsx([["a", "b"], [1, 2]])).status_code == 400
    resp = _post_bytes(client, "faux.xlsx", b"%PDF-1.4 pas un classeur")
    assert resp.status_code == 400 and "Excel" in resp.get_json()["error"]
    assert list(upload_dir.iterdir()) == []


@pytest.mark.parametrize("name", ["doc.pdf", "old.xls", "notes.txt", "image.png"])
def test_formats_non_acceptes(client, upload_dir, name):
    assert _post_bytes(client, name, b"x").status_code == 400
    assert list(upload_dir.iterdir()) == []
