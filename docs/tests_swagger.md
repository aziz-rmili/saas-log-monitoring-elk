# Tests de l'API avec Swagger

Documentation interactive : <http://localhost:8000/api/docs> (spécification : `app/openapi.yaml`).

## Méthode

1. Ouvrir la page Swagger, déplier une route, cliquer sur **Try it out**, remplir les paramètres puis **Execute**.
2. Relever le **code de réponse** et le **corps** renvoyés, et faire une capture dans `captures/swagger/`.
3. Comparer avec le résultat attendu et remplir la colonne *Résultat*.

Préparation (dans le terminal WSL, dossier du projet) :
```bash
head -101 data/logs_test.csv > data/petit.csv     # 100 logs : s'indexe en quelques secondes
echo "test" > data/test.txt                       # fichier d'extension interdite
```

## Scénarios

| N° | Route | Test | Paramètres | Résultat attendu | Résultat | Capture |
|---|---|---|---|---|---|---|
| 1 | `GET /health` | État des services | aucun | 200, `status: healthy` | | `01_health.png` |
| 2 | `POST /api/v1/files` | Contrôle à blanc d'un fichier valide | `file` = `logs_test.csv`, `dry_run` = true | 200, `valid: true`, `nb_lines: 10000`, aperçu | | `02_dry_run.png` |
| 3 | `POST /api/v1/files` | Fichier avec un mauvais en-tête | `file` = `mauvais.csv` | 400, « En-tête CSV incorrect » avec le détail | | `03_fichier_invalide.png` |
| 4 | `POST /api/v1/files` | Extension interdite | `file` = `test.txt` | 400, « Extension non autorisée » | | `04_extension.png` |
| 5 | `POST /api/v1/files` | Dépôt d'un fichier valide | `file` = `petit.csv` | 201, `status: en_attente`, `nb_lines: 100` | | `05_upload.png` |
| 6 | `GET /api/v1/files` | Liste des fichiers | aucun | 200, `petit.csv` présent, puis `indexé` après quelques secondes | | `06_liste_fichiers.png` |
| 7 | `GET /api/v1/files/{file_id}` | Détail d'un fichier | `file_id` copié depuis le test 5 | 200, `status: indexé`, `nb_logs: 100` | | `07_detail_fichier.png` |
| 8 | `GET /api/v1/files/{file_id}` | Identifiant inconnu | `file_id` = `abc` | 404, « Fichier introuvable » | | `08_fichier_inconnu.png` |
| 9 | `GET /api/v1/logs` | Filtres combinés | `level` = ERROR, `service` = billing, `size` = 3 | 200, 3 logs ERROR du service billing | | `09_recherche_filtres.png` |
| 10 | `GET /api/v1/logs` | Recherche de texte | `q` = timeout | 200, messages contenant « timeout » | | `10_recherche_texte.png` |
| 11 | `GET /api/v1/logs` | Période | `from` = 2026-11-05, `to` = 2026-11-06 | 200, logs de ces deux jours seulement | | `11_recherche_dates.png` |
| 12 | `GET /api/v1/logs` | Niveau invalide | `level` = BLABLA | 400, message listant les niveaux possibles | | `12_niveau_invalide.png` |
| 13 | `GET /api/v1/logs/{log_id}` | Détail d'un log | `log_id` = champ `id` d'un résultat des tests 9 à 11 | 200, le log complet | | `13_detail_log.png` |
| 14 | `GET /api/v1/logs/{log_id}` | Log inconnu | `log_id` = `inconnu` | 404, « Log introuvable » | | `14_log_inconnu.png` |
| 15 | `GET /api/v1/stats` | Statistiques | aucun | 200, `total_logs`, `errors`, `by_level`, `timeline` | | `15_stats.png` |
| 16 | `GET /api/v1/searches` | Historique des recherches | `limit` = 5 | 200, les recherches des tests 9 à 12 | | `16_historique.png` |

## Conclusion

Les 8 routes de l'API (7 routes métier plus `/health`) sont couvertes par 16 scénarios : cas nominaux,
fichiers et paramètres invalides (codes 400), ressources inconnues (codes 404). Les codes de réponse sont
conformes à la spécification `app/openapi.yaml`, dont la cohérence avec les routes réelles est vérifiée
automatiquement par `tests/test_docs.py`.
