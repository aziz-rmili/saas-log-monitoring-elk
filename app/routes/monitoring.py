"""API de l'alerting et du module IA."""
from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, jsonify, request

from services import alerts, anomaly, clients

monitoring_bp = Blueprint("monitoring", __name__, url_prefix="/api/v1")


def _public(doc: dict) -> dict:
    out = {k: v for k, v in doc.items() if k != "_id"}
    for key, value in out.items():
        if hasattr(value, "isoformat"):
            out[key] = value.replace(microsecond=0).isoformat() + "Z"
    if "_id" in doc:
        out["id"] = str(doc["_id"])
    return out


def _rule_id(value):
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


@monitoring_bp.get("/alerts/rules")
def list_rules():
    items = [_public(d) for d in clients.get_mongo().alert_rules.find().sort("created_at", 1)]
    return jsonify(total=len(items), items=items, metrics=alerts.METRICS)


@monitoring_bp.post("/alerts/rules")
def create_rule():
    try:
        rule = alerts.parse_rule(request.get_json(silent=True) or {})
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    rule["created_at"] = alerts.utcnow()
    rule["_id"] = clients.get_mongo().alert_rules.insert_one(rule).inserted_id
    return jsonify(_public(rule)), 201


@monitoring_bp.patch("/alerts/rules/<rule_id>")
def toggle_rule(rule_id):
    enabled = (request.get_json(silent=True) or {}).get("enabled")
    if not isinstance(enabled, bool):
        return jsonify(error="Champ « enabled » attendu (true ou false)"), 400
    oid = _rule_id(rule_id)
    rules = clients.get_mongo().alert_rules
    if oid is None or rules.update_one({"_id": oid}, {"$set": {"enabled": enabled}}).matched_count == 0:
        return jsonify(error="Règle introuvable"), 404
    return jsonify(_public(rules.find_one({"_id": oid})))


@monitoring_bp.delete("/alerts/rules/<rule_id>")
def delete_rule(rule_id):
    oid = _rule_id(rule_id)
    if oid is None or clients.get_mongo().alert_rules.delete_one({"_id": oid}).deleted_count == 0:
        return jsonify(error="Règle introuvable"), 404
    return "", 204


@monitoring_bp.get("/alerts")
def list_alerts():
    items = [_public(d) for d in clients.get_mongo().alerts.find().sort("triggered_at", -1).limit(100)]
    return jsonify(total=len(items), items=items)


@monitoring_bp.post("/alerts/check")
def check_now():
    triggered = alerts.check_rules(clients.get_es(), clients.get_mongo(), clients.get_redis())
    return jsonify(total=len(triggered), items=[_public(a) for a in triggered])


@monitoring_bp.post("/webhook-demo")
def webhook_demo():
    """Récepteur de démonstration : prouve que la notification webhook part bien."""
    text = str((request.get_json(silent=True) or {}).get("text") or "")[:300]
    if not text:
        return jsonify(error="Champ « text » attendu"), 400
    clients.get_mongo().notifications.insert_one({"text": text, "received_at": alerts.utcnow()})
    return jsonify(received=True), 201


@monitoring_bp.get("/webhook-demo")
def webhook_received():
    items = [_public(d) for d in clients.get_mongo().notifications.find().sort("received_at", -1).limit(20)]
    return jsonify(total=len(items), items=items)


@monitoring_bp.get("/anomalies")
def list_anomalies():
    """Résultats de la dernière détection. all=true : toutes les tranches, pas seulement les anomalies."""
    db = clients.get_mongo()
    run = db.anomaly_runs.find_one()
    if request.args.get("all", "").lower() == "true":
        cursor = db.anomaly_windows.find().sort("start", 1)
    else:
        cursor = db.anomaly_windows.find({"anomaly": True}).sort("score", -1).limit(100)
    items = [_public({k: v for k, v in d.items() if k != "_id"}) for d in cursor]
    return jsonify(run=_public({k: v for k, v in run.items() if k != "_id"}) if run else None,
                   total=len(items), items=items)


@monitoring_bp.post("/anomalies/run")
def run_anomalies():
    try:
        summary = anomaly.run_detection(clients.get_es(), clients.get_mongo())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(_public(summary))
