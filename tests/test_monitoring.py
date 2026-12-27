"""Alerting, module IA, worker et import du dashboard Kibana."""
import io
import json

import pytest

import config
import setup_kibana
import worker
from services import alerts, anomaly, clients


@pytest.fixture
def no_email(monkeypatch):
    monkeypatch.setattr(config, "ALERT_EMAIL_TO", "")


class FakeSMTP:
    sent, logins, tls = [], [], []

    def __init__(self, host, port, timeout, context=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self, context):
        self.tls.append(True)

    def login(self, user, password):
        self.logins.append((user, password))

    def send_message(self, message):
        self.sent.append(message)


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.sent, FakeSMTP.logins, FakeSMTP.tls = [], [], []
    for name, value in (("SMTP_HOST", "smtp.test"), ("SMTP_SECURITY", "starttls"), ("SMTP_USER", "moi@exemple.test"),
                        ("SMTP_PASSWORD", "secret"), ("ALERT_EMAIL_TO", "dest@exemple.test")):
        monkeypatch.setattr(config, name, value)
    monkeypatch.setattr(alerts.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(alerts.smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def add_rule(client, **over):
    data = {"name": "Lenteur", "metric": "slow_requests", "threshold": 5, **over}
    return client.post("/api/v1/alerts/rules", json=data)


def test_crud_des_regles(client):
    created = add_rule(client)
    assert created.status_code == 201
    rule_id = created.get_json()["id"]
    assert client.get("/api/v1/alerts/rules").get_json()["total"] == 1
    patched = client.patch(f"/api/v1/alerts/rules/{rule_id}", json={"enabled": False})
    assert patched.get_json()["enabled"] is False
    assert client.patch(f"/api/v1/alerts/rules/{rule_id}", json={}).status_code == 400
    assert client.delete(f"/api/v1/alerts/rules/{rule_id}").status_code == 204
    assert client.delete(f"/api/v1/alerts/rules/{rule_id}").status_code == 404
    assert client.patch("/api/v1/alerts/rules/xx", json={"enabled": True}).status_code == 404


@pytest.mark.parametrize("bad", [{"name": ""}, {"metric": "cpu"}, {"threshold": 0}, {"window_minutes": "abc"}])
def test_regle_invalide(client, bad):
    assert add_rule(client, **bad).status_code == 400


def test_alerte_declenchee_une_seule_fois_pendant_le_cooldown(client, es, db, no_email):
    add_rule(client)
    es.count_value = 8
    assert client.post("/api/v1/alerts/check").get_json()["total"] == 1
    assert client.post("/api/v1/alerts/check").get_json()["total"] == 0
    listed = client.get("/api/v1/alerts").get_json()["items"]
    assert listed[0]["value"] == 8 and listed[0]["notification"] .startswith("email non configuré")


def test_sous_le_seuil_pas_d_alerte(client, es, no_email):
    add_rule(client)
    es.count_value = 4
    assert client.post("/api/v1/alerts/check").get_json()["total"] == 0


def test_cooldown_sans_redis(client, es, db, no_email, redis_client, monkeypatch):
    add_rule(client, metric="errors")
    es.count_value = 9
    monkeypatch.setattr(redis_client, "set", lambda *a, **k: (_ for _ in ()).throw(ConnectionError()))
    assert len(alerts.check_rules(es, db, redis_client)) == 1
    assert alerts.check_rules(es, db, redis_client) == []


def test_taux_d_erreurs_ignore_les_tres_petits_volumes(es):
    rule = {**alerts.DEFAULT_RULE, "metric": "error_rate", "service": "billing"}
    es.count_value = 3
    assert alerts.measure(es, rule) == (0, 3)
    es.count_value = 20
    assert alerts.measure(es, rule) == (100.0, 20)


def test_alerte_envoyee_par_email(client, es, smtp):
    add_rule(client)
    es.count_value = 8
    item = client.post("/api/v1/alerts/check").get_json()["items"][0]
    assert item["notification"] == "email envoyé à dest@exemple.test"
    message = smtp.sent[0]
    assert message["To"] == "dest@exemple.test" and "Lenteur" in message["Subject"]
    assert "Valeur mesurée : 8" in message.get_content()
    assert smtp.tls and smtp.logins == [("moi@exemple.test", "secret")]


def test_email_de_test(client, smtp, monkeypatch):
    assert client.post("/api/v1/alerts/test-email").get_json()["sent"] is True
    monkeypatch.setattr(config, "SMTP_SECURITY", "ssl")
    assert client.post("/api/v1/alerts/test-email").status_code == 200
    monkeypatch.setattr(config, "SMTP_PASSWORD", "")
    assert client.post("/api/v1/alerts/test-email").status_code == 400


def test_echec_smtp_signale_sans_planter(smtp, monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError("connexion refusée")
    monkeypatch.setattr(alerts.smtplib, "SMTP", refuse)
    assert alerts.notify({"rule_name": "R", "value": 9, "threshold": 5}).startswith("échec")


def windows(n=200):
    normal = [{"service": "billing", "start": f"2026-11-01T{i:05d}", "count": 30 + i % 3, "error_rate": 0.03,
               "avg_ms": 230 + i % 7, "p95_ms": 500 + i % 11} for i in range(n)]
    normal[10].update(error_rate=0.6)
    normal[20].update(avg_ms=2500, p95_ms=6000)
    return normal


def test_le_modele_isole_les_tranches_anormales():
    scored = anomaly.score_windows(windows(), contamination=0.02)
    assert scored[10]["anomaly"] and scored[10]["reason"] == "taux d'erreurs élevé"
    assert scored[20]["anomaly"] and ("temps" in scored[20]["reason"] or "lentes" in scored[20]["reason"])
    assert sum(w["anomaly"] for w in scored) <= 6


def test_pas_assez_de_donnees():
    with pytest.raises(ValueError):
        anomaly.score_windows(windows(30)[:30])


def aggregations():
    bucket = lambda w: {"key_as_string": w["start"], "doc_count": w["count"], "errors": {"doc_count": 1},
                        "avg": {"value": w["avg_ms"]}, "p95": {"values": {"95.0": w["p95_ms"]}}}
    return {"services": {"buckets": [{"key": "billing", "windows": {"buckets": [bucket(w) for w in windows(80)]}}]}}


def test_analyse_complete_par_l_api(client, es, db):
    assert client.get("/api/v1/anomalies").get_json()["run"] is None
    assert client.post("/api/v1/anomalies/run").status_code == 400      # pas de données
    es.aggregations = aggregations()
    summary = client.post("/api/v1/anomalies/run").get_json()
    assert summary["windows"] == 80 and summary["anomalies"] >= 1
    assert client.get("/api/v1/anomalies").get_json()["total"] == summary["anomalies"]
    assert client.get("/api/v1/anomalies?all=true").get_json()["total"] == 80


def test_worker_survit_aux_pannes_et_cree_la_regle_par_defaut(es, db, redis_client, no_email, monkeypatch):
    es.aggregations = aggregations()
    es.count_value = 10
    worker.tick(run_model=True)
    assert db.alert_rules.count_documents({}) == 1 and db.alerts.count_documents({}) == 1
    assert db.anomaly_windows.count_documents({}) == 80
    monkeypatch.setattr(clients, "get_es", lambda: (_ for _ in ()).throw(RuntimeError()))
    worker.tick(run_model=True)                      # aucune exception ne sort


def test_import_du_dashboard(monkeypatch, tmp_path):
    export = tmp_path / "d.ndjson"
    export.write_text('{"type":"dashboard"}\n')
    calls = []

    def fake(request, timeout):
        url = getattr(request, "full_url", request)
        calls.append(url)
        if url.endswith("/api/status"):
            return io.BytesIO(b'{"status":{"overall":{"level":"available"}}}')
        return io.BytesIO(b'{"success":true,"successCount":5}')
    monkeypatch.setattr(setup_kibana, "EXPORT", export)
    monkeypatch.setattr(setup_kibana.urllib.request, "urlopen", fake)
    setup_kibana.main()
    assert calls[-1].endswith("_import?overwrite=true")


def test_le_dashboard_versionne_contient_trois_visualisations():
    from pathlib import Path
    path = Path(__file__).resolve().parent.parent / "kibana" / "saas-dashboard.ndjson"
    types = [json.loads(line)["type"] for line in path.read_text(encoding="utf-8").splitlines()]
    assert types.count("lens") == 3 and types.count("dashboard") == 1


def test_evaluation_du_modele():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parent.parent / "scripts" / "evaluate_model.py"
    spec = importlib.util.spec_from_file_location("evaluate_model", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    incidents = [{"service": "billing", "type": "erreurs", "start": "2026-11-01T10:00:00+00:00", "end": "2026-11-01T10:30:00+00:00"}]
    rows = [{"service": "billing", "start": f"2026-11-01T{t}:00.000Z", "anomaly": flag}
            for t, flag in (("10:00", True), ("10:15", False), ("11:00", True))]
    result = module.evaluate(rows, incidents, lambda w: w["anomaly"])
    assert result["precision"] == 0.5 and result["rappel"] == 0.5 and result["incidents_detectes"] == "1/1"
