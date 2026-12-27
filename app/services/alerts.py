"""Alerting : règles stockées dans MongoDB, vérifiées dans Elasticsearch, notifiées par email."""
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import config

METRICS = {
    "slow_requests": "Requêtes lentes (nombre)",
    "errors": "Logs ERROR et CRITICAL (nombre)",
    "error_rate": "Taux d'erreurs (%)",
}
DEFAULT_RULE = {
    "name": "Temps de réponse > 3 s", "metric": "slow_requests", "threshold": 5, "latency_ms": config.SLOW_THRESHOLD_MS,
    "window_minutes": 15, "service": "", "cooldown_minutes": 15, "enabled": True,
}
MIN_LOGS_FOR_RATE = 10      # un taux calculé sur 2 logs ne veut rien dire


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_rule(data: dict) -> dict:
    """Vérifie une règle reçue par l'API. Lève ValueError avec un message clair."""
    name = str(data.get("name") or "").strip()
    if not 1 <= len(name) <= 80:
        raise ValueError("Le nom est obligatoire (80 caractères maximum)")
    metric = data.get("metric")
    if metric not in METRICS:
        raise ValueError(f"Mesure invalide. Valeurs possibles : {', '.join(METRICS)}")

    def number(key, minimum, maximum):
        try:
            value = float(data.get(key, DEFAULT_RULE[key]))
        except (TypeError, ValueError):
            raise ValueError(f"« {key} » : nombre attendu")
        if not minimum <= value <= maximum:
            raise ValueError(f"« {key} » hors limites ({minimum} à {maximum})")
        return int(value) if value.is_integer() else value

    return {
        "name": name, "metric": metric,
        "threshold": number("threshold", 1, 1_000_000),
        "latency_ms": number("latency_ms", 1, 600_000),
        "window_minutes": number("window_minutes", 1, 1440),
        "cooldown_minutes": number("cooldown_minutes", 1, 1440),
        "service": str(data.get("service") or "").strip()[:80],
        "enabled": bool(data.get("enabled", True)),
    }


def ensure_default_rule(db) -> None:
    if db.alert_rules.count_documents({}) == 0:
        db.alert_rules.insert_one({**DEFAULT_RULE, "created_at": utcnow()})


def measure(es, rule: dict):
    """Retourne (valeur mesurée, nombre de logs) sur la fenêtre de la règle."""
    filters = [{"range": {"@timestamp": {"gte": f"now-{int(rule['window_minutes'])}m", "lte": "now"}}}]
    if rule.get("service"):
        filters.append({"term": {"service": rule["service"]}})

    def count(extra=None):
        query = {"bool": {"filter": filters + ([extra] if extra else [])}}
        return es.count(index=config.LOGS_INDEX, ignore_unavailable=True, query=query)["count"]

    total = count()
    if rule["metric"] == "slow_requests":
        return count({"range": {"response_time_ms": {"gt": rule["latency_ms"]}}}), total
    errors = count({"terms": {"level": ["ERROR", "CRITICAL"]}})
    if rule["metric"] == "errors":
        return errors, total
    rate = round(100 * errors / total, 1) if total >= MIN_LOGS_FOR_RATE else 0
    return rate, total


def _in_cooldown(db, redis, rule) -> bool:
    """Vrai si la règle s'est déjà déclenchée récemment. Sinon, démarre la période de silence."""
    seconds = int(rule["cooldown_minutes"] * 60)
    try:
        return not redis.set(f"alert:cooldown:{rule['_id']}", "1", nx=True, ex=seconds)
    except Exception:       # Redis indisponible : on se base sur l'historique MongoDB
        since = utcnow() - timedelta(seconds=seconds)
        return db.alerts.find_one({"rule_id": str(rule["_id"]), "triggered_at": {"$gte": since}}) is not None


def email_configured() -> bool:
    ready = bool(config.SMTP_HOST and config.ALERT_EMAIL_TO)
    # sans chiffrement (serveur de test local) aucun identifiant n'est demandé
    return ready and (config.SMTP_SECURITY == "none" or bool(config.SMTP_USER and config.SMTP_PASSWORD))


def send_email(subject: str, text: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = config.SMTP_USER or "logmonitor@localhost"
    message["To"] = config.ALERT_EMAIL_TO
    message.set_content(text)
    context = ssl.create_default_context()
    if config.SMTP_SECURITY == "ssl":
        server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=15, context=context)
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15)
    with server:
        if config.SMTP_SECURITY == "starttls":
            server.starttls(context=context)
        if config.SMTP_SECURITY != "none" and config.SMTP_USER:
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(message)


def notify(alert: dict) -> str:
    """Envoie l'alerte par email et retourne le résultat, affiché dans la page Alertes."""
    if not email_configured():
        return "email non configuré (fichier .env)"
    text = (f"Règle : {alert['rule_name']}\n"
            f"Valeur mesurée : {alert['value']} (seuil {alert['threshold']})\n"
            f"Service : {alert.get('service') or 'tous'}\n"
            f"Fenêtre : {alert.get('window_minutes', '?')} minutes\n\n"
            "Détails : http://localhost:8000/alerts\n")
    try:
        send_email(f"[LogMonitor] Alerte : {alert['rule_name']}", text)
        return f"email envoyé à {config.ALERT_EMAIL_TO}"
    except (OSError, smtplib.SMTPException) as exc:
        return f"échec de l'email ({type(exc).__name__})"


def check_rules(es, db, redis) -> list:
    """Vérifie toutes les règles actives et retourne les alertes déclenchées."""
    triggered = []
    for rule in db.alert_rules.find({"enabled": True}):
        value, total = measure(es, rule)
        reached = value > rule["threshold"] if rule["metric"] == "error_rate" else value >= rule["threshold"]
        if not reached or _in_cooldown(db, redis, rule):
            continue
        alert = {"rule_id": str(rule["_id"]), "rule_name": rule["name"], "metric": rule["metric"], "value": value,
                 "threshold": rule["threshold"], "total_logs": total, "service": rule.get("service", ""),
                 "window_minutes": rule["window_minutes"], "triggered_at": utcnow()}
        alert["notification"] = notify({k: v for k, v in alert.items() if k != "_id"})
        db.alerts.insert_one(alert)
        triggered.append(alert)
    return triggered
