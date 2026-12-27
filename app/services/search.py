"""Recherche dans les logs (Elasticsearch) : lecture des paramètres, requête, statistiques."""
import math
import re
from datetime import datetime

import config
from services.validation import LEVELS

SORT_FIELDS = ("@timestamp", "level", "service", "http_status", "response_time_ms")
DEFAULT_SIZE = 50
MAX_SIZE = 100
MAX_WINDOW = 10000            # limite d'Elasticsearch : from + size <= 10 000

_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _split(value) -> list:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _parse_date(name: str, value: str) -> str:
    value = value.strip()
    try:
        if _DATE_ONLY.match(value):
            datetime.strptime(value, "%Y-%m-%d")
        else:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"Paramètre « {name} » invalide : date attendue "
                         "(ex. 2026-11-07 ou 2026-11-07T10:30:00Z)")
    return value


def _int(name: str, value, default, minimum, maximum):
    if value in (None, ""):
        return default
    try:
        number = int(value)
    except ValueError:
        raise ValueError(f"Paramètre « {name} » invalide : entier attendu")
    if not minimum <= number <= maximum:
        raise ValueError(f"Paramètre « {name} » hors limites ({minimum} à {maximum})")
    return number


def normalize_params(args) -> dict:
    """Lit et valide les paramètres de recherche. Lève ValueError avec un message clair si invalide."""
    q = (args.get("q") or "").strip()
    if len(q) > 200:
        raise ValueError("Paramètre « q » trop long (200 caractères maximum)")

    levels = [lvl.upper() for lvl in _split(args.get("level"))]
    invalid = [lvl for lvl in levels if lvl not in LEVELS]
    if invalid:
        raise ValueError(f"Niveau(x) invalide(s) : {', '.join(invalid)}. Valeurs possibles : {', '.join(LEVELS)}")

    sort = args.get("sort") or "@timestamp"
    if sort not in SORT_FIELDS:
        raise ValueError(f"Paramètre « sort » invalide. Valeurs possibles : {', '.join(SORT_FIELDS)}")
    order = (args.get("order") or "desc").lower()
    if order not in ("asc", "desc"):
        raise ValueError("Paramètre « order » invalide. Valeurs possibles : asc, desc")

    page = _int("page", args.get("page"), 1, 1, MAX_WINDOW)
    size = _int("size", args.get("size"), DEFAULT_SIZE, 1, MAX_SIZE)
    if page * size > MAX_WINDOW:
        raise ValueError("Pagination limitée aux 10 000 premiers résultats : affinez vos filtres")

    date_from = _parse_date("from", args["from"]) if args.get("from") else None
    date_to = _parse_date("to", args["to"]) if args.get("to") else None

    return {
        "q": q,
        "level": levels,
        "service": _split(args.get("service")),
        "endpoint": _split(args.get("endpoint")),
        "http_status": _int("http_status", args.get("http_status"), None, 100, 599),
        "date_from": date_from,
        "date_to": date_to,
        "sort": sort,
        "order": order,
        "page": page,
        "size": size,
    }


def has_criteria(params: dict) -> bool:
    """Vrai si la recherche contient au moins un critère (texte ou filtre)."""
    return bool(params["q"] or params["level"] or params["service"] or params["endpoint"]
                or params["http_status"] is not None or params["date_from"] or params["date_to"])


def _bound(value: str) -> str:
    # une date seule couvre toute la journée : "||/d" arrondit au début (gte) ou à la fin (lte) du jour
    return value + "||/d" if _DATE_ONLY.match(value) else value


def build_search_kwargs(params: dict) -> dict:
    """Construit les arguments de la requête Elasticsearch (Query DSL)."""
    filters = []
    for field in ("level", "service", "endpoint"):
        if params[field]:
            filters.append({"terms": {field: params[field]}})
    if params["http_status"] is not None:
        filters.append({"term": {"http_status": params["http_status"]}})

    time_range = {}
    if params["date_from"]:
        time_range["gte"] = _bound(params["date_from"])
    if params["date_to"]:
        time_range["lte"] = _bound(params["date_to"])
    if time_range:
        filters.append({"range": {"@timestamp": time_range}})

    must = []
    if params["q"]:
        must.append({"match": {"message": {"query": params["q"], "operator": "and"}}})

    return {
        "index": config.LOGS_INDEX,
        "query": {"bool": {"must": must, "filter": filters}},
        "sort": [{params["sort"]: {"order": params["order"]}}],
        "from_": (params["page"] - 1) * params["size"],
        "size": params["size"],
        "track_total_hits": True,
        "ignore_unavailable": True,
    }


def run_search(es, params: dict) -> dict:
    resp = es.search(**build_search_kwargs(params))
    total = resp["hits"]["total"]["value"]
    items = [{"id": h["_id"], "index": h["_index"], **h["_source"]} for h in resp["hits"]["hits"]]
    return {
        "total": total,
        "page": params["page"],
        "size": params["size"],
        "pages": math.ceil(total / params["size"]) if total else 0,
        "took_ms": resp.get("took"),
        "items": items,
    }


def get_log(es, log_id: str):
    resp = es.search(index=config.LOGS_INDEX, query={"ids": {"values": [log_id]}}, size=1,
                     ignore_unavailable=True)
    hits = resp["hits"]["hits"]
    if not hits:
        return None
    hit = hits[0]
    return {"id": hit["_id"], "index": hit["_index"], **hit["_source"]}


def get_stats(es) -> dict:
    resp = es.search(
        index=config.LOGS_INDEX, size=0, track_total_hits=True, ignore_unavailable=True,
        aggs={
            "by_level": {"terms": {"field": "level", "size": 10}},
            "by_service": {"terms": {"field": "service", "size": 20}},
            "errors": {"filter": {"terms": {"level": ["ERROR", "CRITICAL"]}}},
            "last_24h": {"filter": {"range": {"@timestamp": {"gte": "now-24h"}}}},
            "slow": {"filter": {"range": {"response_time_ms": {"gt": config.SLOW_THRESHOLD_MS}}}},
            "avg_response": {"avg": {"field": "response_time_ms"}},
            "timeline": {"date_histogram": {"field": "@timestamp", "calendar_interval": "day"}},
        })
    aggs = resp.get("aggregations", {})
    avg = aggs.get("avg_response", {}).get("value")
    return {
        "total_logs": resp["hits"]["total"]["value"],
        "last_24h": aggs.get("last_24h", {}).get("doc_count", 0),
        "errors": aggs.get("errors", {}).get("doc_count", 0),
        "slow_requests": aggs.get("slow", {}).get("doc_count", 0),
        "avg_response_ms": round(avg, 1) if avg is not None else None,
        "by_level": {b["key"]: b["doc_count"] for b in aggs.get("by_level", {}).get("buckets", [])},
        "by_service": {b["key"]: b["doc_count"] for b in aggs.get("by_service", {}).get("buckets", [])},
        "timeline": [{"date": b["key_as_string"][:10], "count": b["doc_count"]}
                     for b in aggs.get("timeline", {}).get("buckets", [])],
    }
