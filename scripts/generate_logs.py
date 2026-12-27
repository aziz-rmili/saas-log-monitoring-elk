#!/usr/bin/env python3
"""Génère des logs SaaS de test (CSV + JSON Lines) contenant des incidents simulés.

Exemples :
    python scripts/generate_logs.py                 # 200 000 logs sur 14 jours dans data/
    python scripts/generate_logs.py -n 5000 --seed 1

Les incidents injectés sont listés dans data/incidents.csv. Ce fichier n'est JAMAIS donné au modèle :
il sert uniquement à mesurer ensuite ce que le modèle a détecté (scripts/evaluate_model.py).
"""
import argparse
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from faker import Faker

# chaque service a ses propres adresses
SERVICES = {
    "auth-service": ["/api/v1/login", "/api/v1/users"],
    "billing": ["/api/v1/invoices", "/api/v1/orders"],
    "api-gateway": ["/api/v1/settings", "/api/v1/users"],
    "notification": ["/api/v1/notifications", "/api/v1/settings"],
    "search": ["/api/v1/search", "/api/v1/reports"],
}
FIELDS = ["@timestamp", "level", "service", "endpoint", "http_status",
          "response_time_ms", "user_id", "client_ip", "message"]
MESSAGES = {
    "DEBUG": ["Cache lookup", "Query plan computed", "Request headers parsed"],
    "INFO": ["Request completed", "User authenticated", "Invoice generated", "Search executed"],
    "WARNING": ["Slow query detected", "Invalid input received", "Retrying upstream call", "Rate limit almost reached"],
    "ERROR": ["Database connection timeout", "Upstream service unavailable", "Unhandled exception in handler"],
    "CRITICAL": ["Database connection pool exhausted", "Service crashed, restarting"],
}
# type d'incident : (taux d'erreurs serveur, multiplicateur du temps de réponse, multiplicateur du trafic)
INCIDENTS = {
    "erreurs": (0.35, 1.0, 1.0),
    "lenteur": (0.03, 4.0, 1.0),
    "pic_trafic": (0.03, 1.0, 4.0),
    "degradation": (0.12, 2.0, 1.0),     # discret : chaque valeur reste sous les seuils habituels
}


def make_log(fake, ts: datetime, service: str, error_rate=0.03, slow=1.0) -> dict:
    r = random.random()
    if r < error_rate:
        status = random.choice([500, 500, 502, 503])
        level = "CRITICAL" if random.random() < 0.1 else "ERROR"
    elif r < error_rate + 0.10:
        status, level = random.choice([400, 401, 403, 404, 429]), "WARNING"
    else:
        status = random.choice([200, 200, 200, 201, 204])
        level = random.choices(["INFO", "DEBUG"], [8, 2])[0]
    response = random.lognormvariate(5.3, 0.6) * slow
    if random.random() < 0.003:          # quelques requêtes lentes isolées, hors incident
        response += random.uniform(3000, 5000)
    return {
        "@timestamp": ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}Z",
        "level": level,
        "service": service,
        "endpoint": random.choice(SERVICES[service]),
        "http_status": status,
        "response_time_ms": round(response, 1),
        "user_id": f"user_{random.randint(1, 300)}",
        "client_ip": fake.ipv4_public(),
        "message": random.choice(MESSAGES[level]),
    }


def plan_incidents(start: datetime, days: int) -> list:
    """Environ 3 incidents par jour, de 30 à 60 minutes, sur un service au hasard."""
    incidents = []
    for i in range(days * 3):
        begin = start + timedelta(hours=8 * i, minutes=random.randint(0, 6 * 60))
        incidents.append({"service": random.choice(list(SERVICES)), "type": list(INCIDENTS)[i % len(INCIDENTS)],
                          "start": begin, "end": begin + timedelta(minutes=random.randint(30, 60))})
    return incidents


def generate(count: int, days: int, now: datetime, fake) -> tuple:
    start = now - timedelta(days=days)
    incidents = plan_incidents(start, days)
    logs = []

    def moment(begin, end):
        return begin + (end - begin) * random.random()

    # trafic normal
    for _ in range(count):
        ts, service = moment(start, now), random.choice(list(SERVICES))
        rates = (0.03, 1.0)
        for inc in incidents:
            if inc["service"] == service and inc["start"] <= ts < inc["end"]:
                rates = INCIDENTS[inc["type"]][:2]
        logs.append(make_log(fake, ts, service, *rates))
    # trafic supplémentaire des pics
    per_service_second = count / (days * 86400 * len(SERVICES))
    for inc in incidents:
        errors, slow, traffic = INCIDENTS[inc["type"]]
        extra = int(per_service_second * (inc["end"] - inc["start"]).total_seconds() * (traffic - 1))
        logs += [make_log(fake, moment(inc["start"], min(inc["end"], now)), inc["service"], errors, slow)
                 for _ in range(extra)]
    logs.sort(key=lambda d: d["@timestamp"])
    return logs, incidents


def write_csv(path, logs):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(logs)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-n", "--count", type=int, default=200_000, help="nombre de logs de base (défaut : 200000)")
    parser.add_argument("--days", type=int, default=14, help="période couverte en jours (défaut : 14)")
    parser.add_argument("--seed", type=int, default=42, help="graine aléatoire (défaut : 42)")
    parser.add_argument("--out", default="data", help="dossier de sortie (défaut : data)")
    args = parser.parse_args()

    random.seed(args.seed)
    Faker.seed(args.seed)
    logs, incidents = generate(args.count, args.days, datetime.now(timezone.utc), Faker("fr_FR"))

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "logs_test.csv", logs)
    with open(out / "logs_test.json", "w", encoding="utf-8") as f:
        for log in logs:
            f.write(json.dumps(log, ensure_ascii=False) + "\n")
    with open(out / "incidents.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["service", "type", "start", "end"])
        writer.writerows([i["service"], i["type"], i["start"].isoformat(), i["end"].isoformat()] for i in incidents)

    print(f"{len(logs)} logs et {len(incidents)} incidents : {out / 'logs_test.csv'}, "
          f"{out / 'logs_test.json'}, {out / 'incidents.csv'}")


if __name__ == "__main__":
    main()
