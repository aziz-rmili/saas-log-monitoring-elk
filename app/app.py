"""Point d'entrée de l'application web (Flask)."""
from elastic_transport import ConnectionError as ESConnectionError
from elastic_transport import ConnectionTimeout as ESConnectionTimeout
from flask import Flask, jsonify, render_template, request
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException

import config
from routes.api import api_bp
from routes.docs import docs_bp, swagger_bp
from routes.main import main_bp
from routes.monitoring import monitoring_bp


def create_app() -> Flask:
    application = Flask(__name__)
    # marge de 1 Mo pour les en-têtes du formulaire ; la limite réelle de 100 Mo est celle du sujet
    application.config["MAX_CONTENT_LENGTH"] = (config.MAX_UPLOAD_MB + 1) * 1024 * 1024
    application.register_blueprint(main_bp)
    application.register_blueprint(api_bp)
    application.register_blueprint(monitoring_bp)
    application.register_blueprint(docs_bp)
    application.register_blueprint(swagger_bp)

    @application.errorhandler(413)
    def too_large(_exc):
        return jsonify(error=f"Fichier trop volumineux ({config.MAX_UPLOAD_MB} Mo maximum)"), 413

    @application.errorhandler(ESConnectionError)
    @application.errorhandler(ESConnectionTimeout)
    @application.errorhandler(PyMongoError)
    def service_down(_exc):
        return jsonify(error="Service indisponible (Elasticsearch ou MongoDB) : réessayez dans un instant"), 503

    @application.errorhandler(HTTPException)
    def http_error(exc):
        # les routes /api/ répondent toujours en JSON
        if request.path.startswith("/api/"):
            return jsonify(error=exc.description or exc.name), exc.code
        if exc.code == 404:
            return render_template("404.html"), 404
        return exc

    return application


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
