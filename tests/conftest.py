"""Outils de test : faux Elasticsearch, MongoDB et Redis en mémoire (aucun conteneur nécessaire)."""
import fakeredis
import mongomock
import pytest

import config
from app import create_app
from services import clients


class FakeES:
    """Faux Elasticsearch : enregistre les appels et renvoie des réponses préparées par le test."""

    def __init__(self):
        self.calls = []
        self.hits = []
        self.total = 0
        self.count_value = 0
        self.aggregations = {}

    def search(self, **kwargs):
        self.calls.append(("search", kwargs))
        resp = {"took": 3, "hits": {"total": {"value": self.total}, "hits": self.hits}}
        if self.aggregations:
            resp["aggregations"] = self.aggregations
        return resp

    def count(self, **kwargs):
        self.calls.append(("count", kwargs))
        return {"count": self.count_value}

    def search_calls(self):
        return [kw for name, kw in self.calls if name == "search"]


@pytest.fixture
def es(monkeypatch):
    fake = FakeES()
    monkeypatch.setattr(clients, "get_es", lambda: fake)
    return fake


@pytest.fixture
def db(monkeypatch):
    database = mongomock.MongoClient()["test"]
    monkeypatch.setattr(clients, "get_mongo", lambda: database)
    return database


@pytest.fixture
def redis_client(monkeypatch):
    fake = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(clients, "get_redis", lambda: fake)
    return fake


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def client(es, db, redis_client, upload_dir):
    return create_app().test_client()


# ---------- fichiers d'exemple ----------

CSV_HEADER = "@timestamp,level,service,endpoint,http_status,response_time_ms,user_id,client_ip,message"
CSV_OK = (CSV_HEADER + "\n"
          "2026-11-07T10:30:00.000Z,ERROR,billing,/api/v1/invoices,500,3250.5,user_1,1.2.3.4,Database connection timeout\n"
          "2026-11-07T10:31:00.000Z,INFO,auth-service,/api/v1/login,200,120.0,user_2,5.6.7.8,User authenticated\n")

JSON_OK = ('{"@timestamp": "2026-11-07T10:30:00.000Z", "level": "ERROR", "service": "billing", "message": "Timeout"}\n'
           '{"@timestamp": "2026-11-07T10:31:00.000Z", "level": "INFO", "service": "auth-service", "message": "Login", '
           '"http_status": 200, "response_time_ms": 85.5}\n')


@pytest.fixture
def csv_ok():
    return CSV_OK


@pytest.fixture
def json_ok():
    return JSON_OK
