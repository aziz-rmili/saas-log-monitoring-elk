"""Worker d'alerting (conteneur séparé) : vérifie les règles et relance la détection d'anomalies."""
import logging
import time

import config
from services import alerts, anomaly, clients

log = logging.getLogger("worker")


def tick(run_model: bool) -> None:
    """Un passage du worker. Une panne d'un service ne doit pas arrêter la boucle."""
    try:
        alerts.ensure_default_rule(clients.get_mongo())
        for alert in alerts.check_rules(clients.get_es(), clients.get_mongo(), clients.get_redis()):
            log.warning("ALERTE %s : %s (notification %s)", alert["rule_name"], alert["value"], alert["notification"])
    except Exception:
        log.exception("vérification des alertes impossible")
    if run_model:
        try:
            summary = anomaly.run_detection(clients.get_es(), clients.get_mongo())
            log.info("modèle IA : %s anomalies sur %s tranches", summary["anomalies"], summary["windows"])
        except ValueError as exc:
            log.info("modèle IA : %s", exc)
        except Exception:
            log.exception("détection d'anomalies impossible")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    step = 0
    every = max(1, config.ANOMALY_INTERVAL_SECONDS // config.ALERT_INTERVAL_SECONDS)
    while True:
        tick(step % every == 0)
        step += 1
        time.sleep(config.ALERT_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
