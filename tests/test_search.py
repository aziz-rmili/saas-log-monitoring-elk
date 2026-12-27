import pytest

from services import search


def params(**args):
    return search.normalize_params(args)


def test_valeurs_par_defaut():
    p = params()
    assert (p["page"], p["size"], p["sort"], p["order"]) == (1, 50, "@timestamp", "desc")
    assert not search.has_criteria(p)


def test_filtres_lus_et_normalises():
    p = params(q=" timeout ", level="error,warning", service="billing,auth", http_status="500",
               **{"from": "2026-11-01", "to": "2026-11-07"})
    assert p["q"] == "timeout"
    assert p["level"] == ["ERROR", "WARNING"]
    assert p["service"] == ["billing", "auth"]
    assert p["http_status"] == [500]
    assert search.has_criteria(p)


@pytest.mark.parametrize("bad", [
    {"level": "FATAL"},
    {"sort": "message"},
    {"order": "up"},
    {"page": "0"},
    {"page": "abc"},
    {"size": "101"},
    {"http_status": "42"},
    {"mode": "xor"},
    {"from": "hier"},
    {"to": "2026-13-45"},
    {"q": "x" * 201},
    {"page": "101", "size": "100"},      # dépasse la fenêtre de 10 000 résultats
])
def test_parametres_invalides(bad):
    with pytest.raises(ValueError):
        params(**bad)


def test_requete_sans_critere_cherche_tout():
    kwargs = search.build_search_kwargs(params())
    assert kwargs["query"] == {"bool": {"must": [], "filter": []}}
    assert kwargs["from_"] == 0 and kwargs["size"] == 50
    assert kwargs["sort"] == [{"@timestamp": {"order": "desc"}}]


def test_requete_avec_filtres():
    kwargs = search.build_search_kwargs(params(
        q="timeout", level="ERROR,CRITICAL", service="billing", http_status="500",
        **{"from": "2026-11-01", "to": "2026-11-07"}))
    bool_query = kwargs["query"]["bool"]
    clause = bool_query["must"][0]["multi_match"]
    assert clause["query"] == "timeout" and clause["operator"] == "and" and clause["fuzziness"] == "AUTO"
    assert {"terms": {"level": ["ERROR", "CRITICAL"]}} in bool_query["filter"]
    assert {"terms": {"service": ["billing"]}} in bool_query["filter"]
    assert {"terms": {"http_status": [500]}} in bool_query["filter"]
    time_range = [f for f in bool_query["filter"] if "range" in f][0]["range"]["@timestamp"]
    # une date seule couvre toute la journée
    assert time_range == {"gte": "2026-11-01||/d", "lte": "2026-11-07||/d"}


def test_date_avec_heure_non_arrondie():
    kwargs = search.build_search_kwargs(params(**{"from": "2026-11-01T10:30:00Z"}))
    rng = kwargs["query"]["bool"]["filter"][0]["range"]["@timestamp"]
    assert rng == {"gte": "2026-11-01T10:30:00Z"}


def test_pagination_et_tri():
    kwargs = search.build_search_kwargs(params(page="3", size="20", sort="response_time_ms", order="asc"))
    assert kwargs["from_"] == 40 and kwargs["size"] == 20
    assert kwargs["sort"] == [{"response_time_ms": {"order": "asc"}}]


def test_run_search_met_en_forme_la_reponse(es):
    es.total = 120
    es.hits = [{"_id": "a1", "_index": "logs-2026.11.07", "_source": {"level": "ERROR", "message": "m"}}]
    result = search.run_search(es, params(size="50"))
    assert result["total"] == 120 and result["pages"] == 3
    assert result["items"] == [{"id": "a1", "index": "logs-2026.11.07", "level": "ERROR", "message": "m"}]


def test_run_search_sans_resultat(es):
    result = search.run_search(es, params())
    assert result["total"] == 0 and result["pages"] == 0 and result["items"] == []


def test_stats_sans_donnees(es):
    stats = search.get_stats(es)
    assert stats["total_logs"] == 0 and stats["avg_response_ms"] is None
    assert stats["by_level"] == {} and stats["timeline"] == []


def test_stats_avec_agregations(es):
    es.total = 100
    es.aggregations = {
        "by_level": {"buckets": [{"key": "INFO", "doc_count": 80}, {"key": "ERROR", "doc_count": 20}]},
        "errors": {"doc_count": 20}, "last_24h": {"doc_count": 30}, "slow": {"doc_count": 5},
        "avg_response": {"value": 212.345},
        "timeline": {"buckets": [{"key_as_string": "2026-11-07T00:00:00.000Z", "doc_count": 100}]},
    }
    stats = search.get_stats(es)
    assert stats["errors"] == 20 and stats["slow_requests"] == 5 and stats["avg_response_ms"] == 212.3
    assert stats["by_level"] == {"INFO": 80, "ERROR": 20}
    assert stats["timeline"] == [{"date": "2026-11-07", "count": 100}]


def test_mode_au_moins_un_mot_et_recherche_exacte():
    kwargs = search.build_search_kwargs(params(q="timeout payment", mode="any", exact="1", file="a.csv"))
    assert kwargs["query"]["bool"]["must"][0]["multi_match"]["operator"] == "or"
    assert "suggest" not in kwargs
    assert {"terms": {"source_file": ["a.csv"]}} in kwargs["query"]["bool"]["filter"]


def test_correction_orthographique():
    entries = [{"offset": 0, "length": 7, "options": [{"text": "database"}]},
               {"offset": 8, "length": 6, "options": [{"text": "timeout"}]}]
    assert search.apply_suggestions("databse timout", entries) == "database timeout"
    assert search.apply_suggestions("database", [{"offset": 0, "length": 8, "options": []}]) is None


def test_run_search_relance_avec_la_correction():
    class Spelling:
        calls = []

        def search(self, **kwargs):
            self.calls.append(kwargs)
            resp = {"took": 1, "hits": {"total": {"value": 0}, "hits": []}}
            if "suggest" in kwargs:
                resp["suggest"] = {"spelling": [{"offset": 0, "length": 6, "options": [{"text": "timeout"}]}]}
            return resp

    es = Spelling()
    result = search.run_search(es, params(q="timout"))
    assert result["corrected_query"] == "timeout"
    assert es.calls[1]["query"]["bool"]["must"][0]["multi_match"]["query"] == "timeout"


def test_valeurs_des_filtres(es):
    es.aggregations = {"service": {"buckets": [{"key": "search"}, {"key": "billing"}]}}
    assert search.get_filter_values(es)["service"] == ["billing", "search"]
