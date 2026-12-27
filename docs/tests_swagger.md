# Tests de l'API avec Swagger

Documentation interactive : <http://localhost:8000/api/docs> (spécification : `app/openapi.yaml`).

## Méthode

Chaque scénario est exécuté dans Swagger UI (**Try it out** puis **Execute**) sur la stack réelle ; la capture
montre la requête et la réponse (dossier `captures/swagger/`).

## Résultats du 27/12/2026

| N° | Route | Test | Paramètres | Attendu | Obtenu | Capture |
|---|---|---|---|---|---|---|
| 1 | `GET /health` | État des services | aucun | 200 | 200 ✅ | `01_health.png` |
| 2 | `POST /api/v1/files` | Contrôle à blanc d'un CSV valide | `dry_run` = true, fichier `petit.csv` | 200 | 200 ✅ | `02_dry_run.png` |
| 3 | `POST /api/v1/files` | CSV avec un mauvais en-tête | fichier `mauvais.csv` | 400 | 400 ✅ | `03_fichier_invalide.png` |
| 4 | `POST /api/v1/files` | Fichier PDF refusé | fichier `test.pdf` | 400 | 400 ✅ | `04_extension.png` |
| 5 | `POST /api/v1/files` | Dépôt d'un CSV | fichier `petit.csv` | 201 | 201 ✅ | `05_upload_csv.png` |
| 6 | `POST /api/v1/files` | Dépôt d'un classeur Excel | fichier `petit.xlsx` | 201 | 201 ✅ | `06_upload_excel.png` |
| 7 | `GET /api/v1/files` | Liste des fichiers | aucun | 200 | 200 ✅ | `07_liste_fichiers.png` |
| 8 | `GET /api/v1/files/{file_id}` | Détail d'un fichier | `file_id` = file | 200 | 200 ✅ | `08_detail_fichier.png` |
| 9 | `GET /api/v1/files/{file_id}` | Identifiant inconnu | `file_id` = abc | 404 | 404 ✅ | `09_fichier_inconnu.png` |
| 10 | `GET /api/v1/logs` | Filtres combinés | `level` = ERROR, `service` = billing, `size` = 3 | 200 | 200 ✅ | `10_recherche_filtres.png` |
| 11 | `GET /api/v1/logs` | Plusieurs mots avec fautes | `q` = databse timout, `size` = 3 | 200 | 200 ✅ | `11_recherche_correction.png` |
| 12 | `GET /api/v1/logs` | Au moins un des mots | `q` = timeout invoice, `mode` = any, `size` = 3 | 200 | 200 ✅ | `12_recherche_un_des_mots.png` |
| 13 | `GET /api/v1/logs` | Période | `from` = 2026-12-25, `to` = 2026-12-27, `size` = 3 | 200 | 200 ✅ | `13_recherche_dates.png` |
| 14 | `GET /api/v1/logs` | Niveau invalide | `level` = BLABLA | 400 | 400 ✅ | `14_niveau_invalide.png` |
| 15 | `GET /api/v1/logs/{log_id}` | Détail d'un log | aucun | 200 | 200 ✅ | `15_detail_log.png` |
| 16 | `GET /api/v1/logs/{log_id}` | Log inconnu | aucun | 404 | 404 ✅ | `16_log_inconnu.png` |
| 17 | `GET /api/v1/logs/export` | Export CSV | `q` = timeout, `service` = billing | 200 | 200 ✅ | `17_export.png` |
| 18 | `GET /api/v1/filters` | Valeurs des listes de filtres | aucun | 200 | 200 ✅ | `18_filtres.png` |
| 19 | `GET /api/v1/stats` | Statistiques | aucun | 200 | 200 ✅ | `19_stats.png` |
| 20 | `GET /api/v1/searches` | Historique | `limit` = 5 | 200 | 200 ✅ | `20_historique.png` |
| 21 | `POST /api/v1/alerts/rules` | Créer une règle d'alerte | corps JSON | 201 | 201 ✅ | `21_creer_regle.png` |
| 22 | `GET /api/v1/alerts/rules` | Lister les règles | aucun | 200 | 200 ✅ | `22_liste_regles.png` |
| 23 | `PATCH /api/v1/alerts/rules/{rule_id}` | Désactiver une règle | `rule_id` = rule, corps JSON | 200 | 200 ✅ | `23_desactiver_regle.png` |
| 24 | `DELETE /api/v1/alerts/rules/{rule_id}` | Supprimer une règle | `rule_id` = rule | 204 | 204 ✅ | `24_supprimer_regle.png` |
| 25 | `POST /api/v1/alerts/check` | Vérifier les règles | aucun | 200 | 200 ✅ | `25_verifier_alertes.png` |
| 26 | `GET /api/v1/alerts` | Alertes déclenchées | aucun | 200 | 200 ✅ | `26_alertes.png` |
| 27 | `POST /api/v1/webhook-demo` | Recevoir une notification | corps JSON | 201 | 201 ✅ | `27_webhook_post.png` |
| 28 | `GET /api/v1/webhook-demo` | Messages reçus | aucun | 200 | 200 ✅ | `28_webhook_get.png` |
| 29 | `POST /api/v1/anomalies/run` | Lancer le modèle IA | aucun | 200 | 200 ✅ | `29_lancer_ia.png` |
| 30 | `GET /api/v1/anomalies` | Résultats du modèle | aucun | 200 | 200 ✅ | `30_anomalies.png` |

## Conclusion

30 scénarios sur 30 donnent le code attendu. La cohérence entre la spécification et les routes
réelles est aussi vérifiée automatiquement par `tests/test_docs.py`.
