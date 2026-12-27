"""Détection d'anomalies (Isolation Forest, apprentissage non supervisé).

Une « observation » = un service pendant une tranche de 15 minutes. Le modèle classe chaque
observation en « normale » ou « anormale » ; il n'a besoin d'aucune donnée étiquetée.
"""
from collections import defaultdict
from statistics import median

import numpy as np
from sklearn.ensemble import IsolationForest

import config
from services.alerts import utcnow

BUCKET_MINUTES = 15
MIN_LOGS = 5            # tranche trop vide : pas de mesure fiable
MIN_WINDOWS = 50        # en dessous, le modèle n'a pas assez d'exemples
FEATURES = ["volume", "taux_erreurs", "temps_moyen", "temps_p95"]
REASONS = {"volume": "trafic inhabituel", "taux_erreurs": "taux d'erreurs élevé",
           "temps_moyen": "temps de réponse moyen élevé", "temps_p95": "requêtes les plus lentes anormales"}


def fetch_windows(es, days: int = None) -> list:
    """Agrège les logs par service et par tranche de 15 minutes (le calcul est fait par Elasticsearch)."""
    days = days or config.ANOMALY_DAYS
    resp = es.search(
        index=config.LOGS_INDEX, size=0, ignore_unavailable=True,
        query={"range": {"@timestamp": {"gte": f"now-{days}d", "lte": "now"}}},
        aggs={"services": {"terms": {"field": "service", "size": 20}, "aggs": {
            "windows": {"date_histogram": {"field": "@timestamp", "fixed_interval": f"{BUCKET_MINUTES}m",
                                           "min_doc_count": MIN_LOGS},
                        "aggs": {"errors": {"filter": {"terms": {"level": ["ERROR", "CRITICAL"]}}},
                                 "avg": {"avg": {"field": "response_time_ms"}},
                                 "p95": {"percentiles": {"field": "response_time_ms", "percents": [95]}}}}}}})
    windows = []
    for service in resp.get("aggregations", {}).get("services", {}).get("buckets", []):
        for b in service["windows"]["buckets"]:
            windows.append({
                "service": service["key"], "start": b["key_as_string"], "count": b["doc_count"],
                "error_rate": round(b["errors"]["doc_count"] / b["doc_count"], 4),
                "avg_ms": round(b["avg"]["value"] or 0, 1),
                "p95_ms": round(b["p95"]["values"].get("95.0") or 0, 1),
            })
    return windows


def build_features(windows: list) -> np.ndarray:
    """Chaque mesure est comparée à l'habitude DU MÊME service (médiane)."""
    by_service = defaultdict(list)
    for w in windows:
        by_service[w["service"]].append(w)
    usual = {s: {k: median(w[k] for w in ws) for k in ("count", "avg_ms", "p95_ms", "error_rate")}
             for s, ws in by_service.items()}
    rows = []
    for w in windows:
        ref = usual[w["service"]]
        rows.append([
            np.log((w["count"] + 1) / (ref["count"] + 1)),
            w["error_rate"] - ref["error_rate"],
            np.log((w["avg_ms"] + 1) / (ref["avg_ms"] + 1)),
            np.log((w["p95_ms"] + 1) / (ref["p95_ms"] + 1)),
        ])
    return np.array(rows)


def score_windows(windows: list, contamination: float = None) -> list:
    """Ajoute à chaque observation : anomaly (bool), score (plus grand = plus suspect) et reason."""
    if len(windows) < MIN_WINDOWS:
        raise ValueError(f"Pas assez de données : {len(windows)} tranches de {BUCKET_MINUTES} min, "
                         f"il en faut au moins {MIN_WINDOWS}. Déposez davantage de logs récents.")
    x = build_features(windows)
    model = IsolationForest(n_estimators=200, contamination=contamination or config.ANOMALY_CONTAMINATION,
                            random_state=42).fit(x)
    labels, scores = model.predict(x), -model.score_samples(x)
    spread = x.std(axis=0)
    spread[spread == 0] = 1
    deviations = (x - np.median(x, axis=0)) / spread
    result = []
    for w, label, score, dev in zip(windows, labels, scores, deviations):
        main = FEATURES[int(np.argmax(np.abs(dev)))]
        reason = "trafic en baisse" if main == "volume" and dev[0] < 0 else REASONS[main]
        result.append({**w, "anomaly": bool(label == -1), "score": round(float(score), 4),
                       "reason": reason if label == -1 else ""})
    return result


def run_detection(es, db) -> dict:
    """Entraîne le modèle sur la période, enregistre les résultats dans MongoDB et retourne un résumé."""
    scored = score_windows(fetch_windows(es))
    summary = {"run_at": utcnow(), "windows": len(scored), "anomalies": sum(w["anomaly"] for w in scored),
               "bucket_minutes": BUCKET_MINUTES, "contamination": config.ANOMALY_CONTAMINATION}
    db.anomaly_windows.delete_many({})
    db.anomaly_windows.insert_many([dict(w) for w in scored])
    db.anomaly_runs.delete_many({})
    db.anomaly_runs.insert_one(dict(summary))
    return summary
