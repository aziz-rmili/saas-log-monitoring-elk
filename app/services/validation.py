"""Validation des fichiers de logs déposés (CSV ou JSON Lines)."""
import csv
import ipaddress
import json
from datetime import datetime

ALLOWED_EXTENSIONS = {"csv", "json"}
LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

# Ordre des colonnes attendu dans un CSV (le pipeline Logstash lit les colonnes par position)
CSV_COLUMNS = ["@timestamp", "level", "service", "endpoint", "http_status",
               "response_time_ms", "user_id", "client_ip", "message"]
# Champs obligatoires dans chaque log (CSV ou JSON)
REQUIRED_FIELDS = ["@timestamp", "level", "service", "message"]

PREVIEW_ROWS = 10
MAX_ERRORS = 5


class FileValidationError(Exception):
    """Fichier refusé : `message` résume le problème, `details` donne les lignes en cause."""

    def __init__(self, message: str, details=None):
        super().__init__(message)
        self.message = message
        self.details = details or []


def check_record(rec: dict, line_no: int) -> list:
    """Vérifie un log et retourne la liste des erreurs (vide si le log est valide)."""
    for field in REQUIRED_FIELDS:
        if rec.get(field) in (None, ""):
            return [f"ligne {line_no} : champ « {field} » manquant ou vide"]

    errors = []
    ts = str(rec["@timestamp"])
    try:
        datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"ligne {line_no} : @timestamp invalide ({ts!r}), format ISO 8601 attendu")

    if rec["level"] not in LEVELS:
        errors.append(f"ligne {line_no} : niveau « {rec['level']} » invalide (attendu : {', '.join(LEVELS)})")

    status = rec.get("http_status")
    if status not in (None, ""):
        try:
            int(status)
        except (TypeError, ValueError):
            errors.append(f"ligne {line_no} : http_status invalide ({status!r}), entier attendu")

    rt = rec.get("response_time_ms")
    if rt not in (None, ""):
        try:
            float(rt)
        except (TypeError, ValueError):
            errors.append(f"ligne {line_no} : response_time_ms invalide ({rt!r}), nombre attendu")

    # le champ client_ip est de type « ip » dans Elasticsearch : une valeur invalide serait rejetée à l'indexation
    ip = rec.get("client_ip")
    if ip not in (None, ""):
        try:
            ipaddress.ip_address(str(ip))
        except ValueError:
            errors.append(f"ligne {line_no} : client_ip invalide ({ip!r}), adresse IP attendue")
    return errors


def _validate_csv(path) -> dict:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            raise FileValidationError("Le fichier est vide")
        if header and header[0].startswith("﻿"):
            raise FileValidationError("Le fichier contient un BOM UTF-8 : enregistrez-le en « UTF-8 sans BOM »")
        if header != CSV_COLUMNS:
            raise FileValidationError("En-tête CSV incorrect", [
                "attendu : " + ",".join(CSV_COLUMNS),
                "reçu : " + ",".join(header),
            ])

        count, preview, errors = 0, [], []
        for line_no, row in enumerate(reader, start=2):
            if not row:
                continue
            count += 1
            if len(row) != len(CSV_COLUMNS):
                errors.append(f"ligne {line_no} : {len(row)} colonnes au lieu de {len(CSV_COLUMNS)}")
            elif any("\n" in value or "\r" in value for value in row):
                errors.append(f"ligne {line_no} : une valeur contient un retour à la ligne (un log par ligne)")
            else:
                rec = dict(zip(CSV_COLUMNS, row))
                errors += check_record(rec, line_no)
                if len(preview) < PREVIEW_ROWS:
                    preview.append(rec)
            if len(errors) >= MAX_ERRORS:
                break
    return _finish(count, preview, errors)


def _validate_json(path) -> dict:
    count, preview, errors = 0, [], []
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if line_no == 1 and line.startswith("﻿"):
                raise FileValidationError("Le fichier contient un BOM UTF-8 : enregistrez-le en « UTF-8 sans BOM »")
            line = line.strip()
            if not line:
                continue
            if count == 0 and not errors and line.startswith("["):
                raise FileValidationError(
                    "Format JSON non supporté : le fichier semble être un tableau JSON",
                    ["format attendu : JSON Lines (un objet JSON par ligne)"])
            count += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"ligne {line_no} : JSON invalide ({exc.msg})")
            else:
                if not isinstance(rec, dict):
                    errors.append(f"ligne {line_no} : un objet JSON est attendu")
                else:
                    errors += check_record(rec, line_no)
                    if len(preview) < PREVIEW_ROWS:
                        preview.append(rec)
            if len(errors) >= MAX_ERRORS:
                break
    return _finish(count, preview, errors)


def _finish(count: int, preview: list, errors: list) -> dict:
    if errors:
        raise FileValidationError("Fichier invalide : corrigez les lignes ci-dessous", errors[:MAX_ERRORS])
    if count == 0:
        raise FileValidationError("Le fichier ne contient aucun log")
    return {"nb_lines": count, "preview": preview}


def validate_file(path, ext: str) -> dict:
    """Valide le fichier et retourne {"nb_lines": ..., "preview": [10 premiers logs]}."""
    if ext not in ALLOWED_EXTENSIONS:
        raise FileValidationError("Extension non autorisée (formats acceptés : CSV, Excel .xlsx, JSON)")
    try:
        return _validate_csv(path) if ext == "csv" else _validate_json(path)
    except UnicodeDecodeError:
        raise FileValidationError("Le fichier doit être encodé en UTF-8")
