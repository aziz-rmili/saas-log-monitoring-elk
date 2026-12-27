"""API REST /api/v1 : upload, fichiers, recherche de logs, statistiques, historique."""
import csv
import io
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, Response, jsonify, request
from werkzeug.utils import secure_filename

import config
from services import cache, clients, search
from services.excel import excel_to_csv
from services.validation import ALLOWED_EXTENSIONS, CSV_COLUMNS, FileValidationError, validate_file

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

STATUS_PENDING = "en_attente"
STATUS_INDEXED = "indexé"
STATUS_ERROR = "erreur"


# ---------- utilitaires ----------

def _utcnow() -> datetime:
    """Heure UTC sans fuseau (c'est ce que MongoDB stocke et relit)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso(dt):
    return dt.replace(microsecond=0).isoformat() + "Z" if dt else None


def _file_to_dict(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "filename": doc["filename"],
        "stored_name": doc["stored_name"],
        "type": doc["type"],
        "size_mb": doc["size_mb"],
        "nb_lines": doc["nb_lines"],
        "status": doc["status"],
        "nb_logs": doc.get("nb_logs"),
        "uploaded_at": _iso(doc.get("uploaded_at")),
        "indexed_at": _iso(doc.get("indexed_at")),
    }


def _error(message: str, status: int, details=None):
    body = {"error": message}
    if details:
        body["details"] = details
    return jsonify(body), status


def _ensure_trailing_newline(path: Path) -> None:
    """Logstash n'émet une ligne qu'une fois son retour à la ligne reçu : sans lui, la dernière
    ligne du fichier ne serait jamais indexée. On termine donc le fichier par « \\n » si besoin."""
    with open(path, "rb+") as f:
        f.seek(-1, os.SEEK_END)
        if f.read(1) != b"\n":
            f.write(b"\n")


def _refresh_status(db, doc: dict) -> dict:
    """Met à jour le statut d'un fichier « en attente » en comptant ses logs dans Elasticsearch."""
    if doc["status"] != STATUS_PENDING:
        return doc
    try:
        count = clients.get_es().count(index=config.LOGS_INDEX, ignore_unavailable=True,
                                       query={"term": {"source_file": doc["stored_name"]}})["count"]
    except Exception:
        return doc  # Elasticsearch injoignable : on garde le statut actuel

    update = {}
    if count >= doc["nb_lines"]:
        update = {"status": STATUS_INDEXED, "nb_logs": count, "indexed_at": _utcnow()}
    elif _utcnow() - doc["uploaded_at"] > timedelta(minutes=config.INDEXING_TIMEOUT_MIN):
        update = {"status": STATUS_ERROR, "nb_logs": count}  # rien ou seulement une partie indexée
    elif count > 0:
        update = {"nb_logs": count}  # indexation en cours
    if update:
        db.files.update_one({"_id": doc["_id"]}, {"$set": update})
        doc = {**doc, **update}
    return doc


def _record_search(params: dict, total: int) -> None:
    """Ajoute la recherche à l'historique (MongoDB), sauf si la même vient d'être enregistrée."""
    entry = {
        "query": params["q"],
        "filters": {
            "mode": params["mode"], "file": params["file"],
            "level": params["level"], "service": params["service"], "endpoint": params["endpoint"],
            "http_status": params["http_status"], "from": params["date_from"], "to": params["date_to"],
        },
    }
    try:
        searches = clients.get_mongo().searches
        since = _utcnow() - timedelta(seconds=config.SEARCH_HISTORY_DEDUP_SECONDS)
        if searches.find_one({**entry, "searched_at": {"$gte": since}}):
            return
        searches.insert_one({**entry, "results": total, "searched_at": _utcnow()})
    except Exception:
        pass  # l'historique ne doit jamais bloquer une recherche


# ---------- fichiers ----------

@api_bp.post("/files")
def upload_file():
    """Dépose un fichier de logs (champ de formulaire « file »). dry_run=true : valide sans enregistrer."""
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return _error("Aucun fichier reçu (champ de formulaire « file » attendu)", 400)

    original = secure_filename(uploaded.filename)
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if ext not in ALLOWED_EXTENSIONS | {"xlsx"}:
        return _error("Extension non autorisée (formats acceptés : CSV, Excel .xlsx, JSON)", 400)

    dry_run = request.form.get("dry_run", "").lower() in ("1", "true", "yes")
    # un classeur Excel est converti : Logstash ne reçoit que du CSV ou du JSON
    target_name = original.rsplit(".", 1)[0] + ".csv" if ext == "xlsx" else original
    stored_name = f"{uuid.uuid4().hex[:8]}_{target_name}"
    upload_dir = Path(config.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    final_path = upload_dir / stored_name
    # le fichier est d'abord écrit en « .part » : Logstash (qui lit *.csv et *.json) ne voit
    # jamais un fichier incomplet ou invalide
    tmp_path = upload_dir / (stored_name + ".part")
    excel_path = upload_dir / (stored_name + ".xlsx.part")

    try:
        if ext == "xlsx":
            uploaded.save(excel_path)
            try:
                excel_to_csv(excel_path, tmp_path)
            finally:
                excel_path.unlink(missing_ok=True)
            result = validate_file(tmp_path, "csv")
        else:
            uploaded.save(tmp_path)
            result = validate_file(tmp_path, ext)
    except FileValidationError as exc:
        tmp_path.unlink(missing_ok=True)
        return _error(exc.message, 400, exc.details)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    if dry_run:
        tmp_path.unlink(missing_ok=True)
        return jsonify(valid=True, filename=original, nb_lines=result["nb_lines"], preview=result["preview"])

    _ensure_trailing_newline(tmp_path)
    os.replace(tmp_path, final_path)
    doc = {
        "filename": original,
        "stored_name": stored_name,
        "type": ext,
        "size_mb": round(final_path.stat().st_size / 1048576, 2),
        "nb_lines": result["nb_lines"],
        "status": STATUS_PENDING,
        "nb_logs": 0,
        "uploaded_at": _utcnow(),
    }
    doc["_id"] = clients.get_mongo().files.insert_one(doc).inserted_id
    return jsonify(file=_file_to_dict(doc), preview=result["preview"]), 201


@api_bp.get("/files")
def list_files():
    db = clients.get_mongo()
    docs = [_refresh_status(db, d) for d in db.files.find().sort("uploaded_at", -1).limit(100)]
    return jsonify(total=len(docs), items=[_file_to_dict(d) for d in docs])


@api_bp.get("/files/<file_id>")
def get_file(file_id):
    try:
        oid = ObjectId(file_id)
    except (InvalidId, TypeError):
        return _error("Fichier introuvable", 404)
    db = clients.get_mongo()
    doc = db.files.find_one({"_id": oid})
    if doc is None:
        return _error("Fichier introuvable", 404)
    return jsonify(_file_to_dict(_refresh_status(db, doc)))


# ---------- logs ----------

@api_bp.get("/logs")
def search_logs():
    """Recherche : q, level, service, endpoint, http_status, from, to, sort, order, page, size."""
    try:
        params = search.normalize_params(request.args)
    except ValueError as exc:
        return _error(str(exc), 400)

    key = cache.make_key("cache:search", params)
    result = cache.get_json(key)
    cached = result is not None
    if not cached:
        result = search.run_search(clients.get_es(), params)
        cache.set_json(key, result, config.SEARCH_CACHE_TTL)

    # historique : seulement la première page d'une recherche qui a au moins un critère
    if params["page"] == 1 and search.has_criteria(params):
        _record_search(params, result["total"])

    return jsonify({**result, "cached": cached})


def _csv_cell(value) -> str:
    """Valeur de cellule CSV. Un texte commençant par = + - @ serait pris pour une formule par Excel :
    on le préfixe d'une apostrophe (protection contre l'injection de formules)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


@api_bp.get("/logs/export")
def export_logs():
    """Export CSV des résultats d'une recherche (mêmes filtres que /logs), au plus EXPORT_MAX_ROWS lignes."""
    try:
        params = search.normalize_params(request.args)
    except ValueError as exc:
        return _error(str(exc), 400)
    params = {**params, "page": 1, "size": config.EXPORT_MAX_ROWS}
    result = search.run_search(clients.get_es(), params)

    buffer = io.StringIO()
    buffer.write("\ufeff")  # BOM : Excel reconnaît l'UTF-8 (accents)
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for item in result["items"]:
        writer.writerow([_csv_cell(item.get(col)) for col in CSV_COLUMNS])

    filename = f"logs_export_{_utcnow().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(buffer.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Exported-Rows": str(len(result["items"])),
        "X-Total-Results": str(result["total"]),
    })


@api_bp.get("/logs/<log_id>")
def get_log(log_id):
    log = search.get_log(clients.get_es(), log_id)
    if log is None:
        return _error("Log introuvable", 404)
    return jsonify(log)


@api_bp.get("/filters")
def filter_values():
    """Valeurs proposées par les listes de filtres (services, endpoints, codes HTTP, fichiers)."""
    values = cache.get_json("filters:values")
    if values is None:
        values = search.get_filter_values(clients.get_es())
        names = {d["stored_name"]: d["filename"] for d in clients.get_mongo().files.find()}
        values["file"] = [{"value": v, "label": f"{names.get(v, v)} ({v[:8]})"} for v in values["file"]]
        cache.set_json("filters:values", values, config.STATS_CACHE_TTL)
    return jsonify(values)


# ---------- statistiques et historique ----------

@api_bp.get("/stats")
def stats():
    key = "stats:global"
    data = cache.get_json(key)
    if data is None:
        data = search.get_stats(clients.get_es())
        data["files"] = clients.get_mongo().files.count_documents({})
        cache.set_json(key, data, config.STATS_CACHE_TTL)
    return jsonify(data)


@api_bp.get("/searches")
def list_searches():
    try:
        limit = int(request.args.get("limit", 20))
    except ValueError:
        return _error("Paramètre « limit » invalide : entier attendu", 400)
    limit = max(1, min(limit, 100))
    docs = clients.get_mongo().searches.find().sort("searched_at", -1).limit(limit)
    items = [{"id": str(d["_id"]), "query": d["query"], "filters": d["filters"],
              "results": d["results"], "searched_at": _iso(d["searched_at"])} for d in docs]
    return jsonify(total=len(items), items=items)
