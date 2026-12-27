"""Documentation interactive de l'API (Swagger UI) : /api/docs, spécification : /api/openapi.yaml."""
from pathlib import Path

from flask import Blueprint, Response
from flask_swagger_ui import get_swaggerui_blueprint

SPEC_PATH = Path(__file__).resolve().parent.parent / "openapi.yaml"

docs_bp = Blueprint("docs", __name__)


@docs_bp.get("/api/openapi.yaml")
def openapi_spec():
    return Response(SPEC_PATH.read_text(encoding="utf-8"), mimetype="application/yaml")


swagger_bp = get_swaggerui_blueprint(
    "/api/docs", "/api/openapi.yaml",
    config={"app_name": "API de monitoring de logs", "docExpansion": "list", "displayRequestDuration": True},
)
