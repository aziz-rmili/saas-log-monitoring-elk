#!/usr/bin/env python3
"""Compare les détections du modèle aux incidents injectés (data/incidents.csv) et à une règle fixe.

    python3 scripts/evaluate_model.py          # après « Relancer l'analyse » dans la page Anomalies IA
"""
import argparse
import csv
import json
import urllib.request
from datetime import datetime, timedelta

BUCKET = timedelta(minutes=15)
MIN_OVERLAP = timedelta(minutes=5)      # une tranche est « incident » si elle en contient au moins 5 minutes


def parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def baseline(window: dict) -> bool:
    """Règle fixe de comparaison : p95 > 3 s ou plus de 15 % d'erreurs."""
    return window["p95_ms"] > 3000 or window["error_rate"] > 0.15


def evaluate(windows: list, incidents: list, predict) -> dict:
    tp = fp = fn = 0
    found = {}
    for window in windows:
        start = parse(window["start"])
        hits = [i for i, inc in enumerate(incidents) if inc["service"] == window["service"]
                and min(start + BUCKET, parse(inc["end"])) - max(start, parse(inc["start"])) >= MIN_OVERLAP]
        flagged = predict(window)
        tp += bool(hits and flagged)
        fp += bool(flagged and not hits)
        fn += bool(hits and not flagged)
        for i in hits:
            found[i] = found.get(i, False) or flagged
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    by_type = {}
    for i, detected in found.items():
        total = by_type.setdefault(incidents[i]["type"], [0, 0])
        total[0] += detected
        total[1] += 1
    return {"precision": round(precision, 2), "rappel": round(recall, 2),
            "f1": round(2 * precision * recall / (precision + recall), 2) if precision + recall else 0.0,
            "fausses_alertes": fp, "incidents_detectes": f"{sum(found.values())}/{len(found)}",
            "par_type": {name: f"{a}/{b}" for name, (a, b) in sorted(by_type.items())}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--incidents", default="data/incidents.csv")
    parser.add_argument("--url", default="http://localhost:8000/api/v1/anomalies?all=true")
    args = parser.parse_args()
    with urllib.request.urlopen(args.url, timeout=60) as response:
        windows = json.load(response)["items"]
    with open(args.incidents, encoding="utf-8") as f:
        incidents = list(csv.DictReader(f))
    print(f"{len(windows)} tranches de 15 minutes, {len(incidents)} incidents injectés")
    for name, predict in (("Isolation Forest", lambda w: w["anomaly"]), ("Règle fixe", baseline)):
        print(f"\n{name} : {json.dumps(evaluate(windows, incidents, predict), ensure_ascii=False)}")


if __name__ == "__main__":
    main()
