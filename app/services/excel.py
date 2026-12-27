"""Conversion d'un classeur Excel (.xlsx) en CSV, lu ensuite par Logstash comme les autres CSV."""
import csv
import zipfile
from datetime import date, datetime, timezone

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from services.validation import FileValidationError

MAX_EXCEL_ROWS = 500_000


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        # Excel ne stocke pas de fuseau : les heures sont considérées comme UTC
        if value.tzinfo:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.isoformat(timespec="milliseconds") + "Z"
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))          # 200.0 -> 200 (code HTTP)
    return str(value).strip()


def excel_to_csv(source, target) -> None:
    """Écrit la première feuille du classeur `source` dans le fichier CSV `target`."""
    try:
        with open(source, "rb") as stream:
            workbook = load_workbook(stream, read_only=True, data_only=True)
            try:
                sheet = workbook.worksheets[0]
                width = None
                with open(target, "w", newline="", encoding="utf-8") as out:
                    writer = csv.writer(out, lineterminator="\n")
                    for number, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                        if number > MAX_EXCEL_ROWS:
                            raise FileValidationError(f"Classeur trop grand ({MAX_EXCEL_ROWS} lignes maximum)")
                        cells = [_cell(v) for v in row]
                        if not any(cells):
                            continue
                        if width is None:       # en-tête : on ignore les colonnes vides à droite
                            while cells and not cells[-1]:
                                cells.pop()
                            width = len(cells)
                        elif not any(cells[width:]):
                            cells = (cells + [""] * width)[:width]
                        writer.writerow(cells)
            finally:
                workbook.close()
    except (InvalidFileException, zipfile.BadZipFile, KeyError, IndexError, OSError) as exc:
        raise FileValidationError("Fichier Excel illisible : enregistrez-le au format .xlsx") from exc
