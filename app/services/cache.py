"""Cache Redis. Si Redis est indisponible, l'application continue de fonctionner (sans cache)."""
import hashlib
import json

from services import clients


def make_key(prefix: str, payload: dict) -> str:
    digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return f"{prefix}:{digest}"


def get_json(key: str):
    try:
        value = clients.get_redis().get(key)
        return json.loads(value) if value else None
    except Exception:
        return None


def set_json(key: str, value, ttl: int) -> None:
    try:
        clients.get_redis().setex(key, ttl, json.dumps(value))
    except Exception:
        pass
