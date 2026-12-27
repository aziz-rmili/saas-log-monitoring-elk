"""Swagger : la documentation OpenAPI doit rester identique aux routes réellement exposées."""
import re
from pathlib import Path

import yaml
import pytest

from app import create_app

SPEC = Path(__file__).resolve().parent.parent / "app" / "openapi.yaml"


@pytest.fixture
def client():
    return create_app().test_client()


@pytest.fixture
def spec():
    return yaml.safe_load(SPEC.read_text(encoding="utf-8"))


def test_swagger_ui_page_is_served(client):
    resp = client.get("/api/docs/")
    assert resp.status_code == 200
    assert b"swagger" in resp.data.lower()


def test_openapi_spec_is_served_and_valid_yaml(client):
    resp = client.get("/api/openapi.yaml")
    assert resp.status_code == 200
    data = yaml.safe_load(resp.data)
    assert data["openapi"].startswith("3.")
    assert data["info"]["title"]


def test_every_route_is_documented(spec):
    """Toute route /api/v1 et /health de l'application figure dans la spécification."""
    documented = {(path, m.upper()) for path, ops in spec["paths"].items()
                  for m in ops if m in ("get", "post", "put", "delete", "patch")}
    app = create_app()
    for rule in app.url_map.iter_rules():
        if not (rule.rule.startswith("/api/v1") or rule.rule == "/health"):
            continue
        path = re.sub(r"<(?:[a-z]+:)?(\w+)>", r"{\1}", rule.rule)
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            assert (path, method) in documented, f"{method} {path} n'est pas documenté dans openapi.yaml"


def test_every_documented_path_exists(spec):
    app = create_app()
    routes = {(re.sub(r"<(?:[a-z]+:)?(\w+)>", r"{\1}", r.rule), m)
              for r in app.url_map.iter_rules() for m in r.methods - {"HEAD", "OPTIONS"}}
    for path, ops in spec["paths"].items():
        for method in ops:
            assert (path, method.upper()) in routes, f"{method.upper()} {path} documenté mais inexistant"


def test_all_references_resolve(spec):
    text = SPEC.read_text(encoding="utf-8")
    for kind in ("schemas", "parameters"):
        for ref in set(re.findall(rf'\$ref: "#/components/{kind}/(\w+)"', text)):
            assert ref in spec["components"][kind], f"{kind} {ref} introuvable"
