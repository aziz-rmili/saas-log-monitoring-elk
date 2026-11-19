import pytest

from services.validation import CSV_COLUMNS, FileValidationError, check_record, validate_file

HEADER = ",".join(CSV_COLUMNS)
GOOD_ROW = "2026-11-07T10:30:00Z,ERROR,billing,/api/v1/x,500,10.5,user_1,1.2.3.4,Timeout"


def write(tmp_path, name, content, binary=False):
    path = tmp_path / name
    if binary:
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def test_csv_valide(tmp_path, csv_ok):
    result = validate_file(write(tmp_path, "a.csv", csv_ok), "csv")
    assert result["nb_lines"] == 2
    assert result["preview"][0]["level"] == "ERROR"


def test_json_valide(tmp_path, json_ok):
    result = validate_file(write(tmp_path, "a.json", json_ok), "json")
    assert result["nb_lines"] == 2
    assert result["preview"][1]["http_status"] == 200


def test_apercu_limite_a_10_lignes(tmp_path):
    content = HEADER + "\n" + (GOOD_ROW + "\n") * 25
    result = validate_file(write(tmp_path, "a.csv", content), "csv")
    assert result["nb_lines"] == 25
    assert len(result["preview"]) == 10


def test_extension_refusee(tmp_path):
    with pytest.raises(FileValidationError, match="Extension"):
        validate_file(write(tmp_path, "a.txt", "x"), "txt")


def test_csv_entete_incorrect(tmp_path):
    with pytest.raises(FileValidationError, match="En-tête") as exc:
        validate_file(write(tmp_path, "a.csv", "a,b,c\n1,2,3\n"), "csv")
    assert "attendu" in exc.value.details[0]


def test_csv_mauvais_nombre_de_colonnes(tmp_path):
    with pytest.raises(FileValidationError) as exc:
        validate_file(write(tmp_path, "a.csv", HEADER + "\n2026-11-07T10:30:00Z,ERROR\n"), "csv")
    assert "ligne 2" in exc.value.details[0]


def test_csv_niveau_invalide(tmp_path):
    row = GOOD_ROW.replace("ERROR", "FATAL")
    with pytest.raises(FileValidationError) as exc:
        validate_file(write(tmp_path, "a.csv", HEADER + "\n" + row + "\n"), "csv")
    assert "niveau" in exc.value.details[0]


def test_csv_date_invalide(tmp_path):
    row = GOOD_ROW.replace("2026-11-07T10:30:00Z", "hier")
    with pytest.raises(FileValidationError) as exc:
        validate_file(write(tmp_path, "a.csv", HEADER + "\n" + row + "\n"), "csv")
    assert "@timestamp" in exc.value.details[0]


def test_csv_vide_ou_sans_logs(tmp_path):
    with pytest.raises(FileValidationError, match="vide"):
        validate_file(write(tmp_path, "a.csv", ""), "csv")
    with pytest.raises(FileValidationError, match="aucun log"):
        validate_file(write(tmp_path, "b.csv", HEADER + "\n"), "csv")


def test_csv_bom_refuse(tmp_path):
    with pytest.raises(FileValidationError, match="BOM"):
        validate_file(write(tmp_path, "a.csv", "﻿" + HEADER + "\n" + GOOD_ROW + "\n"), "csv")


def test_json_invalide(tmp_path):
    with pytest.raises(FileValidationError) as exc:
        validate_file(write(tmp_path, "a.json", '{"a": 1\n'), "json")
    assert "JSON invalide" in exc.value.details[0]


def test_json_tableau_refuse_avec_indication(tmp_path):
    with pytest.raises(FileValidationError, match="tableau JSON") as exc:
        validate_file(write(tmp_path, "a.json", '[{"a": 1}]\n'), "json")
    assert "JSON Lines" in exc.value.details[0]


def test_json_champ_obligatoire_manquant(tmp_path):
    with pytest.raises(FileValidationError) as exc:
        validate_file(write(tmp_path, "a.json", '{"level": "INFO", "service": "x", "message": "m"}\n'), "json")
    assert "@timestamp" in exc.value.details[0]


def test_json_ligne_pas_un_objet(tmp_path):
    with pytest.raises(FileValidationError) as exc:
        validate_file(write(tmp_path, "a.json", '"texte"\n'), "json")
    assert "objet JSON" in exc.value.details[0]


def test_fichier_pas_utf8(tmp_path):
    with pytest.raises(FileValidationError, match="UTF-8"):
        validate_file(write(tmp_path, "a.json", b"\xff\xfe\x00", binary=True), "json")


def test_erreurs_limitees_a_5(tmp_path):
    content = HEADER + "\n" + "2026-11-07T10:30:00Z,FATAL,s,/e,200,1,u,1.1.1.1,m\n" * 20
    with pytest.raises(FileValidationError) as exc:
        validate_file(write(tmp_path, "a.csv", content), "csv")
    assert len(exc.value.details) == 5


def test_csv_ip_invalide(tmp_path):
    row = GOOD_ROW.replace("1.2.3.4", "999.1.1.1")
    with pytest.raises(FileValidationError) as exc:
        validate_file(write(tmp_path, "a.csv", HEADER + "\n" + row + "\n"), "csv")
    assert "client_ip" in exc.value.details[0]


def test_ip_v6_acceptee(tmp_path):
    row = GOOD_ROW.replace("1.2.3.4", "2001:db8::1")
    assert validate_file(write(tmp_path, "a.csv", HEADER + "\n" + row + "\n"), "csv")["nb_lines"] == 1


def test_check_record_statut_et_temps_invalides():
    rec = {"@timestamp": "2026-11-07T10:30:00Z", "level": "INFO", "service": "s", "message": "m",
           "http_status": "abc", "response_time_ms": "x"}
    errors = check_record(rec, 3)
    assert len(errors) == 2
